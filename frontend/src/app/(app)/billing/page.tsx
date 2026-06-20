'use client';

import * as React from 'react';
import Link from 'next/link';
import { PageContainer } from '@/components/layout/PageContainer';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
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
  BarChart3,
  CreditCard,
  DollarSign,
  Loader2,
  PieChart,
  RefreshCw,
  Sparkles,
  TrendingUp,
} from 'lucide-react';

interface CostSummary {
  total_cost: number;
  projected_monthly: number;
  currency: string;
  service_breakdown: Record<string, number>;
  daily_costs: Array<{ date: string; cost: number }>;
  period?: { start: string; end: string };
  billing_status?: string;
  message?: string;
  error_code?: string;
  mock?: boolean;
}

interface BudgetAlert {
  type: string;
  threshold: string;
  message: string;
  current_cost?: number;
  projected_cost?: number;
  budget?: number;
}

interface AlertsData {
  current_cost: number;
  projected_cost: number;
  budget: number;
  alerts: BudgetAlert[];
}

interface AppCost {
  app_id: string;
  app_name: string;
  cost: number;
}

interface BillingHistoryMonth {
  month: string;
  total_cost: number;
  projected_monthly?: number;
}

const CHART_COLORS = ['#3b82f6', '#14b8a6', '#f59e0b', '#ef4444', '#8b5cf6', '#22c55e'];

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

function formatCompactDate(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

function formatMonthLabel(value: string) {
  const date = new Date(`${value}-01T00:00:00`);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString('en-US', { month: 'short' });
}

function buildCostPulse(summary: CostSummary | null, alerts: AlertsData | null, appCosts: AppCost[]) {
  if (!summary) {
    return {
      headline: 'Waiting for AWS billing data.',
      bullets: ['Refresh after Cost Explorer has a little more time to aggregate usage.'],
    };
  }

  const services = Object.entries(summary.service_breakdown).sort(([, a], [, b]) => b - a);
  const dominantService = services[0];
  const dominantApp = appCosts[0];
  const budgetUsage = alerts?.budget ? (summary.total_cost / alerts.budget) * 100 : 0;

  const bullets = [
    dominantService
      ? `${dominantService[0].replace(/^Amazon |^AWS /, '')} is the largest cost driver at ${formatCurrency(dominantService[1], summary.currency)}.`
      : 'No service-level spend has been reported yet.',
    dominantApp
      ? `${dominantApp.app_name} is currently the most expensive application at ${formatCurrency(dominantApp.cost, summary.currency)}.`
      : 'Per-application spend is not visible yet, which usually means the deployed resources are still missing cost allocation tags or have not appeared in Cost Explorer.',
  ];

  if (budgetUsage >= 100) {
    return {
      headline: 'Spending is above the configured monthly budget.',
      bullets: [...bullets, 'Review the highest-cost service and app first before reducing healthy infrastructure.'],
    };
  }

  if (budgetUsage >= 80 || summary.projected_monthly > (alerts?.budget ?? Number.MAX_SAFE_INTEGER)) {
    return {
      headline: 'Spending is healthy right now, but it is trending toward budget pressure.',
      bullets: [...bullets, 'Use the app and service charts below to decide whether to right-size compute or storage before month-end.'],
    };
  }

  return {
    headline: 'Current spend looks controlled for this month.',
    bullets,
  };
}

export default function BillingPage() {
  const [summary, setSummary] = React.useState<CostSummary | null>(null);
  const [alerts, setAlerts] = React.useState<AlertsData | null>(null);
  const [appCosts, setAppCosts] = React.useState<AppCost[]>([]);
  const [history, setHistory] = React.useState<BillingHistoryMonth[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [refreshing, setRefreshing] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const dataRef = React.useRef<{
    summary: CostSummary | null;
    alerts: AlertsData | null;
    appCosts: AppCost[];
    history: BillingHistoryMonth[];
  }>({
    summary: null,
    alerts: null,
    appCosts: [],
    history: [],
  });

  const fetchData = React.useCallback(async (mode: 'initial' | 'refresh' = 'refresh') => {
    if (mode === 'initial' || !dataRef.current.summary) {
      setLoading(true);
    } else {
      setRefreshing(true);
    }

    try {
      setError(null);
      const [summaryRes, alertsRes, appsRes, historyRes] = await Promise.all([
        fetch('/api/billing/summary', { cache: 'no-store' }),
        fetch('/api/billing/alerts', { cache: 'no-store' }),
        fetch('/api/billing/by-app', { cache: 'no-store' }),
        fetch('/api/billing/history?months=6', { cache: 'no-store' }),
      ]);

      if (!summaryRes.ok) {
        throw new Error('Failed to load billing summary');
      }

      const [summaryData, alertsData, appsData, historyData] = await Promise.all([
        summaryRes.json(),
        alertsRes.ok ? alertsRes.json() : Promise.resolve(null),
        appsRes.ok ? appsRes.json() : Promise.resolve({ apps: [] }),
        historyRes.ok ? historyRes.json() : Promise.resolve({ months: [] }),
      ]);

      const next = {
        summary: summaryData as CostSummary,
        alerts: alertsData as AlertsData | null,
        appCosts: Array.isArray(appsData?.apps) ? appsData.apps as AppCost[] : [],
        history: Array.isArray(historyData?.months) ? historyData.months as BillingHistoryMonth[] : [],
      };

      dataRef.current = next;
      setSummary(next.summary);
      setAlerts(next.alerts);
      setAppCosts(next.appCosts);
      setHistory(next.history);
    } catch (fetchError: any) {
      console.error('Failed to fetch billing data:', fetchError);
      setError(fetchError?.message || 'Failed to fetch billing data');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  React.useEffect(() => {
    fetchData('initial');
  }, [fetchData]);

  const totalCost = summary?.total_cost ?? 0;
  const projectedCost = summary?.projected_monthly ?? 0;
  const budget = alerts?.budget ?? 100;
  const budgetUsage = budget > 0 ? (totalCost / budget) * 100 : 0;
  const services = Object.entries(summary?.service_breakdown ?? {}).sort(([, a], [, b]) => b - a);
  const totalServiceCost = services.reduce((sum, [, cost]) => sum + cost, 0);
  const dailyTrend = (summary?.daily_costs ?? []).map((day) => ({
    label: formatCompactDate(day.date),
    fullDate: day.date,
    cost: day.cost,
  }));
  const monthlyTrend = [...history]
    .reverse()
    .map((month) => ({
      label: formatMonthLabel(month.month),
      month: month.month,
      actual: month.total_cost ?? 0,
      projected: month.projected_monthly ?? month.total_cost ?? 0,
    }));

  const currentMonthKey = new Date().toISOString().slice(0, 7);
  const existingCurrentIndex = monthlyTrend.findIndex((point) => point.month === currentMonthKey);
  const currentMonthPoint = {
    label: formatMonthLabel(currentMonthKey),
    month: currentMonthKey,
    actual: totalCost,
    projected: projectedCost || totalCost,
  };

  if (existingCurrentIndex >= 0) {
    monthlyTrend[existingCurrentIndex] = currentMonthPoint;
  } else {
    monthlyTrend.push(currentMonthPoint);
  }

  const appCostChart = appCosts.slice(0, 8).map((app, index) => ({
    ...app,
    shortName: app.app_name.length > 14 ? `${app.app_name.slice(0, 14)}...` : app.app_name,
    fill: CHART_COLORS[index % CHART_COLORS.length],
  }));

  const costPulse = buildCostPulse(summary, alerts, appCosts);

  if (loading) {
    return (
      <PageContainer>
        <div className="flex h-[60vh] items-center justify-center">
          <div className="flex flex-col items-center gap-3">
            <Loader2 className="h-8 w-8 animate-spin text-[var(--accent-blue)]" />
            <p className="text-[var(--text-secondary)]">Loading billing data...</p>
          </div>
        </div>
      </PageContainer>
    );
  }

  return (
    <PageContainer>
      <div className="space-y-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <h1 className="text-2xl font-semibold text-[var(--text-primary)]">Billing & Cost Tracking</h1>
            <p className="mt-1 text-[var(--text-secondary)]">
              Review month-to-date spend, app-level cost concentration, and whether your AWS bill is still on track.
            </p>
          </div>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => fetchData('refresh')}
            disabled={refreshing}
            className="gap-2 self-start lg:self-auto"
          >
            <RefreshCw className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`} />
            Refresh
          </Button>
        </div>

        {error && (
          <Card padding="md" className="border-red-500/30 bg-red-500/10">
            <div className="flex items-center gap-3 text-sm text-red-300">
              <AlertTriangle className="h-4 w-4" />
              {error}
            </div>
          </Card>
        )}

        {summary?.message && (
          <Card
            padding="md"
            className={
              summary.billing_status === 'access_denied'
                ? 'border-amber-500/30 bg-amber-500/10'
                : 'border-blue-500/30 bg-blue-500/10'
            }
          >
            <div className="flex items-start gap-3 text-sm">
              <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0" />
              <div>
                <p>{summary.message}</p>
                {summary.billing_status === 'access_denied' && (
                  <p className="mt-1 text-xs text-[var(--text-secondary)]">
                    Add `ce:GetCostAndUsage` permission to the backend AWS identity to restore live billing graphs.
                  </p>
                )}
              </div>
            </div>
          </Card>
        )}

        {alerts && alerts.alerts.length > 0 && (
          <div className="space-y-2">
            {alerts.alerts.map((alert, index) => (
              <Card
                key={`${alert.type}-${index}`}
                padding="md"
                className={
                  alert.type === 'critical'
                    ? 'border-red-500/30 bg-red-500/10'
                    : alert.type === 'warning'
                      ? 'border-amber-500/30 bg-amber-500/10'
                      : 'border-blue-500/30 bg-blue-500/10'
                }
              >
                <div className="flex items-center gap-3 text-sm">
                  <AlertTriangle className="h-4 w-4" />
                  <span>{alert.message}</span>
                </div>
              </Card>
            ))}
          </div>
        )}

        <div className="grid gap-4 xl:grid-cols-[1.4fr_1fr]">
          <Card padding="lg" className="overflow-hidden border-violet-600 bg-[#7c3aed]">
            <div className="flex flex-col gap-5">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div className="space-y-2">
                  <Badge variant={budgetUsage >= 80 ? 'warning' : 'success'} dot>
                    Cost pulse
                  </Badge>
                  <h2 className="text-xl font-semibold text-white">{costPulse.headline}</h2>
                  <div className="space-y-1 text-sm text-white/70">
                    {costPulse.bullets.map((bullet) => (
                      <p key={bullet}>{bullet}</p>
                    ))}
                  </div>
                </div>
                <div className="rounded-2xl border border-white/15 bg-white/10 p-3 text-white">
                  <Sparkles className="h-5 w-5" />
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-3">
                <CostStat
                  label="Month to date"
                  value={formatCurrency(totalCost, summary?.currency || 'USD')}
                  hint={summary?.period ? `${summary.period.start} to ${summary.period.end}` : 'Current month'}
                  icon={<DollarSign className="h-4 w-4" />}
                />
                <CostStat
                  label="Projected month"
                  value={formatCurrency(projectedCost, summary?.currency || 'USD')}
                  hint={projectedCost >= totalCost ? 'Based on current spend rate' : 'Projection stabilizing'}
                  icon={<TrendingUp className="h-4 w-4" />}
                />
                <CostStat
                  label="Budget usage"
                  value={`${budgetUsage.toFixed(0)}%`}
                  hint={`${formatCurrency(totalCost, summary?.currency || 'USD')} of ${formatCurrency(budget, summary?.currency || 'USD')}`}
                  icon={<CreditCard className="h-4 w-4" />}
                />
              </div>
            </div>
          </Card>

          <Card padding="lg">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-lg font-semibold text-[var(--text-primary)]">Monthly Trend</h2>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">Stored history plus the current live month projection.</p>
              </div>
              <Badge variant="info">{monthlyTrend.length} points</Badge>
            </div>
            <div className="mt-5 h-72">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={monthlyTrend}>
                  <CartesianGrid stroke="rgba(148,163,184,0.12)" vertical={false} />
                  <XAxis dataKey="label" tick={{ fill: 'rgba(148,163,184,0.8)', fontSize: 12 }} axisLine={false} tickLine={false} />
                  <YAxis
                    tick={{ fill: 'rgba(148,163,184,0.8)', fontSize: 12 }}
                    axisLine={false}
                    tickLine={false}
                    width={72}
                    tickFormatter={(value) => `$${Math.round(value)}`}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#020617',
                      border: '1px solid rgba(148,163,184,0.16)',
                      borderRadius: '12px',
                    }}
                    formatter={(value, key) => [formatCurrency(toNumber(value), summary?.currency || 'USD'), key === 'actual' ? 'Actual' : 'Projected']}
                  />
                  <Line type="monotone" dataKey="actual" stroke="#38bdf8" strokeWidth={3} dot={{ r: 3 }} />
                  <Line type="monotone" dataKey="projected" stroke="#f59e0b" strokeWidth={2} strokeDasharray="6 6" dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Card>
        </div>

        <div className="grid gap-4 xl:grid-cols-[1.2fr_0.8fr]">
          <Card padding="lg">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-lg font-semibold text-[var(--text-primary)]">Daily Spend</h2>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">Live day-by-day burn for the current billing window.</p>
              </div>
              <Button variant="ghost" size="sm" asChild>
                <Link href="/monitoring">Compare with monitoring</Link>
              </Button>
            </div>
            <div className="mt-5 h-72">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={dailyTrend}>
                  <defs>
                    <linearGradient id="billingArea" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#3b82f6" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="rgba(148,163,184,0.12)" vertical={false} />
                  <XAxis dataKey="label" tick={{ fill: 'rgba(148,163,184,0.8)', fontSize: 12 }} axisLine={false} tickLine={false} />
                  <YAxis
                    tick={{ fill: 'rgba(148,163,184,0.8)', fontSize: 12 }}
                    axisLine={false}
                    tickLine={false}
                    width={72}
                    tickFormatter={(value) => `$${Math.round(value)}`}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#020617',
                      border: '1px solid rgba(148,163,184,0.16)',
                      borderRadius: '12px',
                    }}
                    formatter={(value) => [formatCurrency(toNumber(value), summary?.currency || 'USD'), 'Spend']}
                    labelFormatter={(label, payload) => payload?.[0]?.payload?.fullDate || label}
                  />
                  <Area type="monotone" dataKey="cost" stroke="#60a5fa" fill="url(#billingArea)" strokeWidth={3} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <Card padding="lg">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-lg font-semibold text-[var(--text-primary)]">Cost by Service</h2>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">Where the account is spending the most right now.</p>
              </div>
              <PieChart className="h-5 w-5 text-[var(--text-secondary)]" />
            </div>
            <div className="mt-5 space-y-4">
              {services.length === 0 ? (
                <div className="rounded-xl border border-dashed border-[var(--border-default)] p-6 text-center text-sm text-[var(--text-secondary)]">
                  No service-level spend has shown up yet.
                </div>
              ) : (
                services.slice(0, 6).map(([service, cost], index) => {
                  const percentage = totalServiceCost > 0 ? (cost / totalServiceCost) * 100 : 0;
                  return (
                    <div key={service} className="space-y-1.5">
                      <div className="flex items-center justify-between gap-3 text-sm">
                        <div className="flex items-center gap-2">
                          <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: CHART_COLORS[index % CHART_COLORS.length] }} />
                          <span className="text-[var(--text-primary)]">{service.replace(/^Amazon |^AWS /, '')}</span>
                        </div>
                        <span className="font-medium text-[var(--text-primary)]">{formatCurrency(cost, summary?.currency || 'USD')}</span>
                      </div>
                      <div className="h-2 overflow-hidden rounded-full bg-[var(--background-tertiary)]">
                        <div
                          className="h-full rounded-full transition-all duration-500"
                          style={{
                            width: `${percentage}%`,
                            backgroundColor: CHART_COLORS[index % CHART_COLORS.length],
                          }}
                        />
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </Card>
        </div>

        <div className="grid gap-4 xl:grid-cols-[1.1fr_0.9fr]">
          <Card padding="lg">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-lg font-semibold text-[var(--text-primary)]">Application Cost Graph</h2>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">Top applications by month-to-date spend.</p>
              </div>
              <BarChart3 className="h-5 w-5 text-[var(--text-secondary)]" />
            </div>
            {appCostChart.length === 0 ? (
              <div className="mt-5 rounded-xl border border-dashed border-[var(--border-default)] p-6 text-center text-sm text-[var(--text-secondary)]">
                Per-app billing is not visible yet. That usually means the app resources still need AWS cost allocation tags or Cost Explorer needs more time to aggregate them.
              </div>
            ) : (
              <>
                <div className="mt-5 h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={appCostChart} layout="vertical" margin={{ left: 8, right: 8 }}>
                      <CartesianGrid stroke="rgba(148,163,184,0.12)" horizontal={false} />
                      <XAxis type="number" tick={{ fill: 'rgba(148,163,184,0.8)', fontSize: 12 }} axisLine={false} tickLine={false} tickFormatter={(value) => `$${Math.round(value)}`} />
                      <YAxis type="category" dataKey="shortName" tick={{ fill: 'rgba(148,163,184,0.8)', fontSize: 12 }} axisLine={false} tickLine={false} width={110} />
                      <Tooltip
                        cursor={{ fill: 'rgba(148,163,184,0.08)' }}
                        contentStyle={{
                          backgroundColor: '#020617',
                          border: '1px solid rgba(148,163,184,0.16)',
                          borderRadius: '12px',
                        }}
                        formatter={(value) => [formatCurrency(toNumber(value), summary?.currency || 'USD'), 'App cost']}
                        labelFormatter={(_, payload) => payload?.[0]?.payload?.app_name || ''}
                      />
                      <Bar dataKey="cost" radius={[0, 8, 8, 0]}>
                        {appCostChart.map((entry) => (
                          <Cell key={entry.app_id} fill={entry.fill} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <div className="mt-4 grid gap-2">
                  {appCostChart.slice(0, 4).map((app) => (
                    <Link
                      key={app.app_id}
                      href={`/applications/${app.app_id}`}
                      className="flex items-center justify-between rounded-xl border border-[var(--border-default)] bg-[var(--background-tertiary)] px-4 py-3 transition-colors hover:border-[var(--border-hover)] hover:bg-[var(--background-hover)]"
                    >
                      <div>
                        <p className="text-sm font-medium text-[var(--text-primary)]">{app.app_name}</p>
                        <p className="text-xs text-[var(--text-secondary)]">Open application details</p>
                      </div>
                      <div className="flex items-center gap-2 text-sm font-medium text-[var(--text-primary)]">
                        {formatCurrency(app.cost, summary?.currency || 'USD')}
                        <ArrowUpRight className="h-4 w-4 text-[var(--text-secondary)]" />
                      </div>
                    </Link>
                  ))}
                </div>
              </>
            )}
          </Card>

          <Card padding="lg">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-lg font-semibold text-[var(--text-primary)]">Quick Checks</h2>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">Fast answers to whether the bill looks normal.</p>
              </div>
              <Sparkles className="h-5 w-5 text-[var(--text-secondary)]" />
            </div>
            <div className="mt-5 space-y-3">
              <QuickCheckRow
                label="Budget posture"
                value={budgetUsage >= 80 ? 'Watch closely' : 'On track'}
                tone={budgetUsage >= 80 ? 'warning' : 'success'}
                detail={`${budgetUsage.toFixed(0)}% of monthly budget used`}
              />
              <QuickCheckRow
                label="Most expensive service"
                value={services[0] ? services[0][0].replace(/^Amazon |^AWS /, '') : 'Not available'}
                tone={services[0] ? 'info' : 'neutral'}
                detail={services[0] ? formatCurrency(services[0][1], summary?.currency || 'USD') : 'No service charges yet'}
              />
              <QuickCheckRow
                label="Most expensive app"
                value={appCosts[0]?.app_name || 'Not available'}
                tone={appCosts[0] ? 'info' : 'neutral'}
                detail={appCosts[0] ? formatCurrency(appCosts[0].cost, summary?.currency || 'USD') : 'Waiting for tag-based cost data'}
              />
              <QuickCheckRow
                label="Data quality"
                value={summary?.mock ? 'Sample data' : 'Live Cost Explorer'}
                tone={summary?.mock ? 'warning' : 'success'}
                detail={summary?.mock ? 'AWS Cost Explorer is not fully connected yet.' : 'Costs are coming from the AWS billing pipeline.'}
              />
            </div>
          </Card>
        </div>
      </div>
    </PageContainer>
  );
}

function CostStat({
  label,
  value,
  hint,
  icon,
}: {
  label: string;
  value: string;
  hint: string;
  icon: React.ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-white/15 bg-white/10 p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs uppercase tracking-[0.18em] text-white/50">{label}</p>
          <p className="mt-2 text-2xl font-semibold text-white">{value}</p>
          <p className="mt-1 text-xs text-white/50">{hint}</p>
        </div>
        <div className="rounded-xl bg-white/15 p-2 text-white">{icon}</div>
      </div>
    </div>
  );
}

function QuickCheckRow({
  label,
  value,
  tone,
  detail,
}: {
  label: string;
  value: string;
  tone: 'success' | 'warning' | 'info' | 'neutral';
  detail: string;
}) {
  return (
    <div className="rounded-xl border border-[var(--border-default)] bg-[var(--background-tertiary)] p-4">
      <div className="flex items-center justify-between gap-3">
        <div>
          <p className="text-sm text-[var(--text-secondary)]">{label}</p>
          <p className="mt-1 font-medium text-[var(--text-primary)]">{value}</p>
          <p className="mt-1 text-xs text-[var(--text-tertiary)]">{detail}</p>
        </div>
        <Badge variant={tone}>{value}</Badge>
      </div>
    </div>
  );
}
