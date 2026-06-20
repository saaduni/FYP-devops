'use client';

import * as React from 'react';
import Link from 'next/link';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import type { Application } from '@/types';
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertTriangle,
  ArrowUpRight,
  Loader2,
  RefreshCw,
  TrendingUp,
} from 'lucide-react';

interface BillingSummary {
  total_cost: number;
  projected_monthly: number;
  currency: string;
  billing_status?: string;
  message?: string;
}

interface BillingHistoryMonth {
  month: string;
  total_cost: number;
  projected_monthly?: number;
}

interface MetricsResponse {
  summary?: {
    cpuAvg?: number;
    memoryAvg?: number;
    requests?: number;
    errorRate?: number;
  };
}

interface ServiceSnapshot {
  appId: string;
  appName: string;
  deploymentId: string;
  cpuAvg: number;
  memoryAvg: number;
  requests: number;
  errorRate: number;
  status: 'healthy' | 'watch' | 'critical';
  summary: string;
}

function formatCurrency(value: number, currency = 'USD') {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency,
    maximumFractionDigits: value >= 100 ? 0 : 2,
  }).format(value);
}

function toNumber(value: number | string | readonly (number | string)[] | null | undefined) {
  if (Array.isArray(value)) {
    return toNumber(value[0]);
  }
  if (typeof value === 'number') return value;
  if (typeof value === 'string') return Number(value) || 0;
  return 0;
}

function formatMonthLabel(value: string) {
  const date = new Date(`${value}-01T00:00:00`);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString('en-US', { month: 'short' });
}

function getMonitoringHref(appId: string) {
  return `/applications/${appId}?tab=monitoring`;
}

function buildSnapshot(app: Application, deploymentId: string, summary: MetricsResponse['summary']): ServiceSnapshot {
  const cpuAvg = Number(summary?.cpuAvg ?? 0);
  const memoryAvg = Number(summary?.memoryAvg ?? 0);
  const requests = Number(summary?.requests ?? 0);
  const errorRate = Number(summary?.errorRate ?? 0);

  if (errorRate >= 1 || cpuAvg >= 85 || memoryAvg >= 90) {
    return {
      appId: app.appId,
      appName: app.name,
      deploymentId,
      cpuAvg,
      memoryAvg,
      requests,
      errorRate,
      status: 'critical',
      summary: `High load or instability detected. CPU ${cpuAvg.toFixed(0)}%, memory ${memoryAvg.toFixed(0)}%, errors ${errorRate.toFixed(2)}%.`,
    };
  }

  if (errorRate > 0.3 || cpuAvg >= 65 || memoryAvg >= 75) {
    return {
      appId: app.appId,
      appName: app.name,
      deploymentId,
      cpuAvg,
      memoryAvg,
      requests,
      errorRate,
      status: 'watch',
      summary: `This service is running, but it is carrying noticeable pressure. CPU ${cpuAvg.toFixed(0)}%, memory ${memoryAvg.toFixed(0)}%, errors ${errorRate.toFixed(2)}%.`,
    };
  }

  return {
    appId: app.appId,
    appName: app.name,
    deploymentId,
    cpuAvg,
    memoryAvg,
    requests,
    errorRate,
    status: 'healthy',
    summary: `Runtime load looks normal. CPU ${cpuAvg.toFixed(0)}%, memory ${memoryAvg.toFixed(0)}%, and errors remain low.`,
  };
}

async function fetchServiceSnapshots(
  monitoredApplications: Array<{ app: Application; deploymentId: string }>,
): Promise<Array<MetricsResponse | null>> {
  return Promise.all(
    monitoredApplications.map(async (item) => {
      try {
        const response = await fetch(
          `/api/monitoring/metrics?envId=${encodeURIComponent(item.deploymentId)}&timeRange=24h`,
          { cache: 'no-store' },
        );
        return response.ok ? ((await response.json()) as MetricsResponse) : null;
      } catch {
        return null;
      }
    }),
  );
}

export function DashboardCommandCenter({
  applications,
}: {
  applications: Application[];
}) {
  const [loading, setLoading] = React.useState(true);
  const [refreshing, setRefreshing] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [snapshots, setSnapshots] = React.useState<ServiceSnapshot[]>([]);
  const [costSummary, setCostSummary] = React.useState<BillingSummary | null>(null);
  const [costHistory, setCostHistory] = React.useState<BillingHistoryMonth[]>([]);
  const [serviceLoading, setServiceLoading] = React.useState(true);
  const [isClient, setIsClient] = React.useState(false);
  const dataRef = React.useRef<{
    snapshots: ServiceSnapshot[];
    costSummary: BillingSummary | null;
    costHistory: BillingHistoryMonth[];
  }>({
    snapshots: [],
    costSummary: null,
    costHistory: [],
  });

  const monitoredApplications = React.useMemo(
    () =>
      applications
        .map((app) => ({
          app,
          deploymentId:
            app.deploymentSummary?.activeDeployment?.deploymentId ||
            app.deploymentSummary?.currentProductionDeployment?.deploymentId ||
            app.deploymentSummary?.latestDeployment?.deploymentId ||
            '',
        }))
        .filter((item) => item.deploymentId)
        .slice(0, 6),
    [applications],
  );
  const hasApplicationData = applications.length > 0;

  const fetchDashboardData = React.useCallback(async (mode: 'initial' | 'refresh' = 'refresh') => {
    if (mode === 'initial' || !dataRef.current.costSummary) {
      setLoading(true);
    } else {
      setRefreshing(true);
    }

    try {
      setError(null);

      const [summaryResponse, historyResponse] = await Promise.all([
        fetch('/api/billing/summary', { cache: 'no-store' }),
        fetch('/api/billing/history?months=6', { cache: 'no-store' }),
      ]);

      if (!summaryResponse.ok) {
        throw new Error('Failed to load dashboard billing data');
      }

      const [summaryPayload, historyPayload] = await Promise.all([
        summaryResponse.json(),
        historyResponse.ok ? historyResponse.json() : Promise.resolve({ months: [] }),
      ]);

      const next = {
        snapshots: dataRef.current.snapshots,
        costSummary: summaryPayload as BillingSummary,
        costHistory: Array.isArray(historyPayload?.months)
          ? historyPayload.months as BillingHistoryMonth[]
          : [],
      };

      dataRef.current = next;
      setSnapshots(next.snapshots);
      setCostSummary(next.costSummary);
      setCostHistory(next.costHistory);
      setServiceLoading(true);

      const metricPayloads = await fetchServiceSnapshots(monitoredApplications);
      const nextSnapshots = monitoredApplications
        .map((item, index) => {
          const payload = metricPayloads[index] as MetricsResponse | null;
          if (!payload?.summary) return null;
          return buildSnapshot(item.app, item.deploymentId, payload.summary);
        })
        .filter((item): item is ServiceSnapshot => item !== null)
        .sort((a, b) => {
          const score = { critical: 0, watch: 1, healthy: 2 };
          return score[a.status] - score[b.status];
        });

      dataRef.current = {
        ...dataRef.current,
        snapshots: nextSnapshots,
      };
      setSnapshots(nextSnapshots);
    } catch (fetchError: any) {
      console.error('Dashboard command center fetch failed:', fetchError);
      setError(fetchError?.message || 'Failed to load dashboard insights');
    } finally {
      setServiceLoading(false);
      setLoading(false);
      setRefreshing(false);
    }
  }, [monitoredApplications]);

  React.useEffect(() => {
    fetchDashboardData('initial');
  }, [fetchDashboardData]);

  React.useEffect(() => {
    setIsClient(true);
  }, []);

  const stressed = snapshots.filter((snapshot) => snapshot.status !== 'healthy');
  const healthyCount = snapshots.filter((snapshot) => snapshot.status === 'healthy').length;
  const costTrend = [...costHistory]
    .reverse()
    .map((month) => ({
      label: formatMonthLabel(month.month),
      month: month.month,
      cost: month.total_cost ?? 0,
      projected: month.projected_monthly ?? month.total_cost ?? 0,
    }));
  const currentMonthKey = new Date().toISOString().slice(0, 7);
  const currentPoint = {
    label: formatMonthLabel(currentMonthKey),
    month: currentMonthKey,
    cost: costSummary?.total_cost ?? 0,
    projected: costSummary?.projected_monthly ?? costSummary?.total_cost ?? 0,
  };
  const currentIndex = costTrend.findIndex((point) => point.month === currentMonthKey);
  if (currentIndex >= 0) {
    costTrend[currentIndex] = currentPoint;
  } else {
    costTrend.push(currentPoint);
  }

  const headline = stressed.length === 0
    ? 'All monitored services are running in a healthy range right now.'
    : stressed.length === 1
      ? `${stressed[0].appName} is the main service showing elevated load right now.`
      : `${stressed.length} services are showing elevated load or errors right now.`;

  return (
    <div className="grid gap-4 xl:grid-cols-[1.25fr_0.75fr]">
      <Card padding="lg" className="overflow-hidden border-violet-600 bg-[#7c3aed]">
        <div className="flex flex-col gap-5">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="space-y-2">
              <Badge variant={stressed.length > 0 ? 'warning' : 'success'} dot>
                AI Operations Summary
              </Badge>
              <h2 className="text-xl font-semibold text-white">{headline}</h2>
              <p className="max-w-2xl text-sm text-white/70">
                {stressed.length === 0
                  ? `${healthyCount || snapshots.length || 0} services with monitoring data look healthy. Use the links below if you want to inspect a specific application.`
                  : "The services below need the closest attention first. Opening one takes you directly into that application's monitoring tab."}
              </p>
            </div>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => fetchDashboardData('refresh')}
              disabled={refreshing}
              className="gap-2 self-start border-white/15 bg-white/15 text-white hover:bg-white/20"
            >
              <RefreshCw className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`} />
              Refresh
            </Button>
          </div>

          {error && (
            <div className="rounded-xl border border-red-400/30 bg-red-500/10 px-4 py-3 text-sm text-red-200">
              {error}
            </div>
          )}

          {costSummary?.message && ['access_denied', 'unavailable'].includes(costSummary.billing_status || '') && (
            <div className="rounded-xl border border-amber-400/25 bg-amber-500/10 px-4 py-3 text-sm text-amber-100">
              {costSummary.message}
            </div>
          )}

          {loading ? (
            <div className="grid gap-3">
              <div className="h-20 animate-pulse rounded-2xl border border-white/15 bg-white/10" />
              <div className="h-20 animate-pulse rounded-2xl border border-white/15 bg-white/10" />
              <div className="h-20 animate-pulse rounded-2xl border border-white/15 bg-white/10" />
            </div>
          ) : (
            <div className="grid gap-3">
              {serviceLoading && (
                <div className="flex items-center gap-3 rounded-2xl border border-white/15 bg-white/10 px-4 py-3 text-sm text-white/70">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Pulling live monitoring signals in the background...
                </div>
              )}
              {(stressed.length > 0 ? stressed : snapshots.slice(0, 3)).map((snapshot) => (
                <Link
                  key={snapshot.appId}
                  href={getMonitoringHref(snapshot.appId)}
                  className="rounded-2xl border border-white/15 bg-white/10 px-4 py-4 transition-all hover:border-white/25 hover:bg-white/15"
                >
                  <div className="flex items-start justify-between gap-4">
                    <div>
                      <div className="flex items-center gap-2">
                        <p className="font-medium text-white">{snapshot.appName}</p>
                        <Badge
                          variant={
                            snapshot.status === 'critical'
                              ? 'error'
                              : snapshot.status === 'watch'
                                ? 'warning'
                                : 'success'
                          }
                        >
                          {snapshot.status === 'critical' ? 'High load' : snapshot.status === 'watch' ? 'Watch' : 'Healthy'}
                        </Badge>
                      </div>
                      <p className="mt-1 text-sm text-white/70">{snapshot.summary}</p>
                    </div>
                    <ArrowUpRight className="mt-0.5 h-4 w-4 flex-shrink-0 text-white/50" />
                  </div>
                  <div className="mt-4 grid gap-2 text-xs text-white/70 sm:grid-cols-4">
                    <MetricPill label="CPU" value={`${snapshot.cpuAvg.toFixed(1)}%`} />
                    <MetricPill label="Memory" value={`${snapshot.memoryAvg.toFixed(1)}%`} />
                    <MetricPill label="Requests" value={snapshot.requests.toLocaleString()} />
                    <MetricPill label="Errors" value={`${snapshot.errorRate.toFixed(2)}%`} />
                  </div>
                </Link>
              ))}

              {snapshots.length === 0 && !hasApplicationData && (
                <div className="rounded-2xl border border-dashed border-white/15 px-4 py-6 text-sm text-white/70"
                  >
                  Application data is still loading or temporarily unavailable, so the AI summary is waiting for live context.
                </div>
              )}

              {snapshots.length === 0 && hasApplicationData && (
                <div className="rounded-2xl border border-dashed border-white/15 px-4 py-6 text-sm text-white/70"
                  >
                  Monitoring signals are not ready yet for the current applications. Open an app's monitoring tab after metrics start arriving from AWS.
                </div>
              )}
            </div>
          )}
        </div>
      </Card>

      <Card padding="lg">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-semibold text-[var(--text-primary)]">Cost Trend</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">Current month cost with projection.</p>
          </div>
          <TrendingUp className="h-5 w-5 text-[var(--text-secondary)]" />
        </div>
        <div className="mt-5 h-56 min-w-0">
          {loading ? (
            <div className="h-full animate-pulse rounded-xl bg-[var(--background-tertiary)]" />
          ) : isClient ? (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={costTrend}>
                <CartesianGrid stroke="rgba(148,163,184,0.12)" vertical={false} />
                <XAxis dataKey="label" tick={{ fill: 'rgba(148,163,184,0.8)', fontSize: 12 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: 'rgba(148,163,184,0.8)', fontSize: 12 }} axisLine={false} tickLine={false} width={64} tickFormatter={(value) => `$${Math.round(value)}`} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#020617',
                    border: '1px solid rgba(148,163,184,0.16)',
                    borderRadius: '12px',
                  }}
                  formatter={(value, key) => [formatCurrency(toNumber(value), costSummary?.currency || 'USD'), key === 'cost' ? 'Actual' : 'Projected']}
                />
                <Line type="monotone" dataKey="cost" stroke="#38bdf8" strokeWidth={3} dot={{ r: 3 }} />
                <Line type="monotone" dataKey="projected" stroke="#f59e0b" strokeWidth={2} strokeDasharray="6 6" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <div className="h-full rounded-xl bg-[var(--background-tertiary)] animate-pulse" />
          )}
        </div>
        <div className="mt-4 grid gap-2 text-sm">
          <SummaryRow label="Month to date" value={formatCurrency(costSummary?.total_cost ?? 0, costSummary?.currency || 'USD')} />
          <SummaryRow label="Projected month" value={formatCurrency(costSummary?.projected_monthly ?? 0, costSummary?.currency || 'USD')} />
          <SummaryRow label="Healthy services" value={`${healthyCount}`} />
          <SummaryRow label="Services needing attention" value={`${stressed.length}`} />
        </div>
      </Card>
    </div>
  );
}

function MetricPill({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-white/15 bg-white/10 px-3 py-2">
      <p className="text-[10px] uppercase tracking-[0.18em] text-white/50">{label}</p>
      <p className="mt-1 font-medium text-white">{value}</p>
    </div>
  );
}

function SummaryRow({
  label,
  value,
  icon,
}: {
  label: string;
  value: string;
  icon?: React.ReactNode;
}) {
  return (
    <div className="flex items-center justify-between rounded-xl border border-[var(--border-default)] bg-[var(--background-tertiary)] px-4 py-3">
      <div className="flex items-center gap-2 text-sm text-[var(--text-secondary)]">
        {icon}
        {label}
      </div>
      <span className="font-medium text-[var(--text-primary)]">{value}</span>
    </div>
  );
}
