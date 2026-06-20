'use client';

import * as React from 'react';
import * as Collapsible from '@radix-ui/react-collapsible';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import type { MetricSeries, TimeRange } from '@/types';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  CartesianGrid,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  Activity,
  BrainCircuit,
  ChevronDown,
  ChevronRight,
  Clock3,
  Cpu,
  Database,
  ExternalLink,
  Globe,
  HardDrive,
  Loader2,
  RefreshCw,
  Server,
  ShieldCheck,
} from 'lucide-react';

interface DeploymentInfo {
  deployment_id?: string;
  deploymentId?: string;
  app_id?: string;
  appName?: string;
  url?: string;
  status?: string;
  created_at?: string;
}

interface MetricsData {
  envId?: string;
  periodStart?: string;
  periodEnd?: string;
  cpuAvg: number;
  cpuP95: number;
  memoryAvg: number;
  requests: number;
  errorRate: number;
  costUsd: number;
  metricSources?: {
    requestCount?: string;
    errorRate?: string;
    responseTime?: string;
  };
  series: MetricSeries[];
}

interface MonitoringOverviewProps {
  deployments: DeploymentInfo[];
}

type Category =
  | 'compute'
  | 'database'
  | 'storage'
  | 'caching'
  | 'observability'
  | 'reliability';

interface CategoryInsight {
  category: Category;
  status: string;
  summary: string;
  actions: string[];
  updatedAt?: string;
}

interface ForecastPayload {
  headline: string;
  bullets: string[];
  actions: string[];
  horizonDays: number;
  updatedAt: string;
}

const CATEGORY_CONFIG: Array<{
  key: Category;
  label: string;
  icon: React.ReactNode;
}> = [
  { key: 'compute', label: 'Compute', icon: <Cpu className="h-4 w-4" /> },
  { key: 'database', label: 'Database', icon: <Database className="h-4 w-4" /> },
  { key: 'storage', label: 'Storage', icon: <HardDrive className="h-4 w-4" /> },
  { key: 'caching', label: 'Caching', icon: <Server className="h-4 w-4" /> },
  { key: 'observability', label: 'Observability', icon: <Activity className="h-4 w-4" /> },
  { key: 'reliability', label: 'Reliability', icon: <ShieldCheck className="h-4 w-4" /> },
];

function average(values: number[]) {
  if (values.length === 0) return 0;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function findSeries(metrics: MetricsData | null, name: string) {
  return metrics?.series.find((entry) => entry.name === name) ?? null;
}

function getTrend(points: { value: number }[]) {
  if (points.length < 4) return 'stable';
  const split = Math.floor(points.length / 2);
  const older = average(points.slice(0, split).map((point) => point.value));
  const recent = average(points.slice(split).map((point) => point.value));
  if (older === 0 && recent > 0) return 'rising';
  if (older === 0) return 'stable';
  const deltaPct = ((recent - older) / older) * 100;
  if (deltaPct >= 15) return 'rising';
  if (deltaPct <= -15) return 'falling';
  return 'stable';
}

function getCompactStatus(category: Category, metrics: MetricsData | null) {
  if (!metrics) return 'Waiting for data';
  switch (category) {
    case 'compute':
      return metrics.cpuAvg >= 75 || metrics.memoryAvg >= 80 ? 'Needs attention' : 'Healthy';
    case 'database':
      return metrics.errorRate >= 1 ? 'Possible pressure' : 'Stable';
    case 'storage':
      return metrics.errorRate > 0.5 ? 'Check if needed' : 'Stable';
    case 'caching':
      return metrics.requests > 0 && getTrend(findSeries(metrics, 'Response Time')?.dataPoints ?? []) === 'rising'
        ? 'Opportunity'
        : 'Okay';
    case 'observability':
      return metrics.requests === 0 ? 'Partial visibility' : 'Good visibility';
    case 'reliability':
      return metrics.errorRate >= 1 ? 'User risk' : 'Healthy';
    default:
      return 'Stable';
  }
}

function getStatusVariant(status: string): 'success' | 'warning' | 'error' | 'neutral' | 'info' {
  const normalized = status.toLowerCase();
  if (normalized.includes('risk')) return 'error';
  if (normalized.includes('attention') || normalized.includes('pressure') || normalized.includes('partial') || normalized.includes('opportunity')) return 'warning';
  if (normalized.includes('waiting')) return 'neutral';
  if (normalized.includes('visibility')) return 'info';
  return 'success';
}

function getMetricCardData(metrics: MetricsData | null) {
  if (!metrics) return [];
  return [
    { label: 'CPU', value: `${metrics.cpuAvg.toFixed(1)}%`, hint: `Peak ${metrics.cpuP95.toFixed(1)}%` },
    { label: 'Memory', value: `${metrics.memoryAvg.toFixed(1)}%`, hint: 'Runtime load' },
    { label: 'Requests', value: metrics.requests.toLocaleString(), hint: 'Current window' },
    { label: 'Errors', value: `${metrics.errorRate.toFixed(2)}%`, hint: 'HTTP 5xx' },
  ];
}

function formatMetricSource(source?: string) {
  switch (source) {
    case 'alb':
      return 'ALB';
    case 'cloudfront':
      return 'CloudFront';
    case 'none':
    default:
      return 'No source';
  }
}

export function MonitoringOverview({ deployments }: MonitoringOverviewProps) {
  const timeRanges: TimeRange[] = ['1h', '6h', '24h', '7d', '30d'];
  const [selectedDeployment, setSelectedDeployment] = React.useState(
    deployments[0]?.deployment_id || deployments[0]?.deploymentId || '',
  );
  const [timeRange, setTimeRange] = React.useState<TimeRange>('24h');
  const [selectedSeriesName, setSelectedSeriesName] = React.useState('CPU Utilization');
  const [metrics, setMetrics] = React.useState<MetricsData | null>(null);
  const [initialLoading, setInitialLoading] = React.useState(true);
  const [isRefreshing, setIsRefreshing] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = React.useState<string | null>(null);
  const [openCategory, setOpenCategory] = React.useState<Category | null>('compute');
  const [insights, setInsights] = React.useState<Partial<Record<Category, CategoryInsight>>>({});
  const [loadingCategory, setLoadingCategory] = React.useState<Partial<Record<Category, boolean>>>({});
  const [selectedAction, setSelectedAction] = React.useState<string | null>(null);
  const [forecast, setForecast] = React.useState<ForecastPayload | null>(null);
  const [forecastLoading, setForecastLoading] = React.useState(false);
  const [analyzingCategory, setAnalyzingCategory] = React.useState<Category | null>(null);
  const metricsRef = React.useRef<MetricsData | null>(null);

  const selected = deployments.find(
    (deployment) => (deployment.deployment_id || deployment.deploymentId) === selectedDeployment,
  );

  const fetchMetrics = React.useCallback(async (deploymentId: string, mode: 'initial' | 'refresh' = 'refresh') => {
    if (mode === 'initial' || !metricsRef.current) {
      setInitialLoading(true);
    } else {
      setIsRefreshing(true);
    }
    setError(null);
    try {
      const res = await fetch(`/api/monitoring/metrics?envId=${deploymentId}&timeRange=${timeRange}`, {
        cache: 'no-store',
      });
      if (!res.ok) throw new Error('Failed to fetch metrics');
      const data = await res.json();
      setMetrics({
        envId: data.summary?.envId,
        periodStart: data.summary?.periodStart,
        periodEnd: data.summary?.periodEnd,
        cpuAvg: data.summary?.cpuAvg ?? 0,
        cpuP95: data.summary?.cpuP95 ?? 0,
        memoryAvg: data.summary?.memoryAvg ?? 0,
        requests: data.summary?.requests ?? 0,
        errorRate: data.summary?.errorRate ?? 0,
        costUsd: data.summary?.costUsd ?? 0,
        metricSources: data.metricSources,
        series: Array.isArray(data.series) ? data.series : [],
      });
      metricsRef.current = {
        envId: data.summary?.envId,
        periodStart: data.summary?.periodStart,
        periodEnd: data.summary?.periodEnd,
        cpuAvg: data.summary?.cpuAvg ?? 0,
        cpuP95: data.summary?.cpuP95 ?? 0,
        memoryAvg: data.summary?.memoryAvg ?? 0,
        requests: data.summary?.requests ?? 0,
        errorRate: data.summary?.errorRate ?? 0,
        costUsd: data.summary?.costUsd ?? 0,
        metricSources: data.metricSources,
        series: Array.isArray(data.series) ? data.series : [],
      };
      setLastUpdated(new Date().toISOString());
    } catch (fetchError: any) {
      console.error('Metrics fetch failed:', fetchError);
      setError(fetchError.message || 'Failed to fetch metrics');
    } finally {
      setInitialLoading(false);
      setIsRefreshing(false);
    }
  }, [timeRange]);

  const fetchCategoryInsight = React.useCallback(async (category: Category) => {
    if (!selectedDeployment) return;
    setAnalyzingCategory(category);
    setLoadingCategory((current) => ({ ...current, [category]: true }));
    try {
      const params = new URLSearchParams({
        envId: selectedDeployment,
        category,
        timeRange,
        appName: selected?.appName || 'application',
      });
      const res = await fetch(`/api/monitoring/recommendations?${params.toString()}`, {
        cache: 'no-store',
      });
      if (!res.ok) throw new Error('Failed to fetch insight');
      const data = await res.json();
      setInsights((current) => ({ ...current, [category]: data }));
    } catch (insightError) {
      console.error('Insight fetch failed:', insightError);
    } finally {
      setAnalyzingCategory((current) => (current === category ? null : current));
      setLoadingCategory((current) => ({ ...current, [category]: false }));
    }
  }, [selected?.appName, selectedDeployment, timeRange]);

  const fetchForecast = React.useCallback(async () => {
    if (!selectedDeployment) return;
    setForecastLoading(true);
    try {
      const params = new URLSearchParams({
        envId: selectedDeployment,
        appName: selected?.appName || 'application',
      });
      const res = await fetch(`/api/monitoring/forecast?${params.toString()}`, {
        cache: 'no-store',
      });
      if (!res.ok) throw new Error('Failed to fetch forecast');
      setForecast(await res.json());
    } catch (forecastError) {
      console.error('Forecast fetch failed:', forecastError);
    } finally {
      setForecastLoading(false);
    }
  }, [selected?.appName, selectedDeployment]);

  React.useEffect(() => {
    if (selectedDeployment) {
      fetchMetrics(selectedDeployment, metricsRef.current ? 'refresh' : 'initial');
    }
  }, [selectedDeployment, timeRange, fetchMetrics]);

  React.useEffect(() => {
    setInsights({});
    setForecast(null);
    setSelectedAction(null);
  }, [selectedDeployment]);

  React.useEffect(() => {
    if (!selectedDeployment) return;
    const interval = window.setInterval(() => {
      fetchMetrics(selectedDeployment);
    }, 30000);
    return () => window.clearInterval(interval);
  }, [selectedDeployment, fetchMetrics]);

  const seriesList = metrics?.series ?? [];
  const selectedSeries =
    seriesList.find((series) => series.name === selectedSeriesName) ??
    seriesList[0] ??
    null;

  React.useEffect(() => {
    if (selectedSeries && selectedSeries.name !== selectedSeriesName) {
      setSelectedSeriesName(selectedSeries.name);
    }
  }, [selectedSeries, selectedSeriesName]);

  if (deployments.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-16 text-center">
        <div className="rounded-full bg-[var(--background-tertiary)] p-4 mb-4">
          <Activity className="h-8 w-8 text-[var(--text-tertiary)]" />
        </div>
        <h3 className="text-lg font-medium text-[var(--text-primary)] mb-2">
          No deployments to monitor
        </h3>
        <p className="text-sm text-[var(--text-secondary)] max-w-md">
          Deploy an application to unlock live charts and AI monitoring guidance.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <Card padding="lg" className="overflow-hidden border-violet-600 bg-[#7c3aed]">
        <div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between">
          <div className="space-y-3">
            <div className="flex items-center gap-2 text-sm text-white/60">
              <BrainCircuit className="h-4 w-4 text-white/80" />
              Compact monitoring workspace
            </div>
            <div>
              <h2 className="text-xl font-semibold text-white">
                {selected?.appName || 'Selected deployment'}
              </h2>
              <p className="mt-1 text-sm text-white/70">
                Focus on one chart, one AI operations section, and forecasting only when you ask for it.
              </p>
            </div>
            {selected?.url && (
              <a
                href={selected.url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-xs text-white/80 hover:underline"
              >
                {selected.url.replace(/^https?:\/\//, '')}
                <ExternalLink className="h-3 w-3" />
              </a>
            )}
          </div>

          <div className="flex max-w-2xl flex-wrap gap-2">
            {deployments.map((deployment) => {
              const deploymentId = deployment.deployment_id || deployment.deploymentId || '';
              const isSelected = deploymentId === selectedDeployment;
              return (
                <button
                  key={deploymentId}
                  onClick={() => setSelectedDeployment(deploymentId)}
                  className={`rounded-xl border px-4 py-2 text-left transition-all ${
                    isSelected
                      ? 'border-white/30 bg-white/15 text-white'
                      : 'border-white/15 bg-white/5 text-white/60 hover:border-white/25'}`}
                >
                  <div className="text-sm font-medium">{deployment.appName || deployment.app_id || 'Unknown app'}</div>
                  <div className="mt-1 text-xs opacity-75">
                    {deployment.status || 'active'} {deployment.created_at ? `• ${getRelativeTime(deployment.created_at)}` : ''}
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </Card>

      <Card padding="lg" className="overflow-hidden">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="space-y-3">
            <div className="flex flex-wrap gap-2">
              {getMetricCardData(metrics).map((item) => (
                <div
                  key={item.label}
                  className="rounded-xl border border-[var(--border-default)] bg-[var(--background-secondary)] px-3 py-2"
                >
                  <div className="text-[11px] uppercase tracking-wide text-[var(--text-tertiary)]">{item.label}</div>
                  <div className="mt-1 text-lg font-semibold text-[var(--text-primary)]">{item.value}</div>
                  <div className="text-xs text-[var(--text-tertiary)]">{item.hint}</div>
                </div>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {seriesList.map((series) => (
                <button
                  key={series.name}
                  onClick={() => setSelectedSeriesName(series.name)}
                  className={`rounded-full px-3 py-1.5 text-xs font-medium transition-colors ${
                    selectedSeries?.name === series.name
                      ? 'bg-[var(--accent-blue)] text-white'
                      : 'bg-[var(--background-secondary)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                  }`}
                >
                  {series.name}
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {timeRanges.map((range) => (
              <button
                key={range}
                onClick={() => setTimeRange(range)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                  timeRange === range
                    ? 'bg-[var(--accent-blue)] text-white'
                    : 'bg-[var(--background-secondary)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                }`}
              >
                {range}
              </button>
            ))}
            <Button
              variant="secondary"
              size="sm"
              onClick={() => selectedDeployment && fetchMetrics(selectedDeployment)}
              disabled={initialLoading || isRefreshing}
            >
              <RefreshCw className={`h-4 w-4 ${(initialLoading || isRefreshing) ? 'animate-spin' : ''}`} />
              Refresh
            </Button>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-[var(--text-tertiary)]">
          <span className="inline-flex items-center gap-1">
            <Clock3 className="h-3.5 w-3.5" />
            {lastUpdated ? `Updated ${new Date(lastUpdated).toLocaleTimeString()}` : 'Waiting for first refresh'}
          </span>
          {selectedSeries && <span>{selectedSeries.dataPoints.length} datapoints</span>}
          {metrics?.metricSources && (
            <>
              <span>Requests: {formatMetricSource(metrics.metricSources.requestCount)}</span>
              <span>Error rate: {formatMetricSource(metrics.metricSources.errorRate)}</span>
              <span>Response time: {formatMetricSource(metrics.metricSources.responseTime)}</span>
            </>
          )}
          {isRefreshing && <span>Refreshing without clearing the current graph...</span>}
          {error && <span className="text-amber-500">{error}</span>}
        </div>

        <div className="mt-4 h-[320px]">
          {initialLoading && !metrics ? (
            <div className="flex h-full items-center justify-center rounded-xl border border-[var(--border-default)] bg-[var(--background-secondary)]">
              <Loader2 className="mr-2 h-4 w-4 animate-spin text-[var(--text-tertiary)]" />
              <span className="text-sm text-[var(--text-secondary)]">Loading metrics...</span>
            </div>
          ) : selectedSeries ? (
            <MetricChartCard series={selectedSeries} />
          ) : (
            <div className="flex h-full items-center justify-center rounded-xl border border-[var(--border-default)] bg-[var(--background-secondary)] text-sm text-[var(--text-secondary)]">
              No chart data is available yet.
            </div>
          )}
        </div>
      </Card>

      <Card padding="lg" className="overflow-hidden border-violet-600 bg-[#7c3aed]">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h3 className="text-lg font-medium text-white">AI monitoring guide</h3>
            <p className="text-sm text-white/70">
              AI analysis now runs only when you ask for it. Refresh updates metrics only and keeps the last AI output in place.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => openCategory && fetchCategoryInsight(openCategory)}
              disabled={!openCategory || Boolean(analyzingCategory)}
              className="border-white/15 bg-white/15 text-white hover:bg-white/20"
            >
              {analyzingCategory ? <Loader2 className="h-4 w-4 animate-spin" /> : <BrainCircuit className="h-4 w-4" />}
              Analyze again
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={fetchForecast}
              disabled={forecastLoading}
              className="border-white/15 bg-white/15 text-white hover:bg-white/20"
            >
              {forecastLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <BrainCircuit className="h-4 w-4" />}
              See AI forecasting
            </Button>
          </div>
        </div>

        <div className="mt-4 space-y-3">
          {CATEGORY_CONFIG.map((category) => {
            const isOpen = openCategory === category.key;
            const insight = insights[category.key];
            const compactStatus = getCompactStatus(category.key, metrics);

            return (
              <Collapsible.Root
                key={category.key}
                open={isOpen}
                onOpenChange={(open) => setOpenCategory(open ? category.key : null)}
              >
                <div className="rounded-2xl border border-white/15 bg-white/10">
                  <Collapsible.Trigger asChild>
                    <button className="flex w-full items-center justify-between gap-4 px-4 py-4 text-left">
                      <div className="flex min-w-0 items-center gap-3">
                        <div className="rounded-xl bg-white/15 p-2 text-white/80">
                          {category.icon}
                        </div>
                        <div className="min-w-0">
                          <div className="text-sm font-medium text-white">{category.label}</div>
                          <div className="text-xs text-white/60">
                            {insight?.summary || `Status: ${compactStatus}`}
                          </div>
                        </div>
                      </div>

                      <div className="flex items-center gap-3">
                        <Badge variant={getStatusVariant(insight?.status || compactStatus)}>
                          {insight?.status || compactStatus}
                        </Badge>
                        {isOpen ? (
                          <ChevronDown className="h-4 w-4 text-white/50" />
                        ) : (
                          <ChevronRight className="h-4 w-4 text-white/50" />
                        )}
                      </div>
                    </button>
                  </Collapsible.Trigger>

                  <Collapsible.Content className="data-[state=open]:animate-slideDown data-[state=closed]:animate-slideUp overflow-hidden">
                    <div className="border-t border-white/15 px-4 py-4">
                      {loadingCategory[category.key] ? (
                        <div className="flex items-center gap-2 text-sm text-white/70">
                          <Loader2 className="h-4 w-4 animate-spin" />
                          Asking AI for a concise summary...
                        </div>
                      ) : insight ? (
                        <div className="space-y-4">
                          <p className="text-sm leading-6 text-white/70">{insight.summary}</p>
                          <div className="flex flex-wrap gap-2">
                            {insight.actions.map((action) => (
                              <button
                                key={action}
                                onClick={() => setSelectedAction(action)}
                                className="rounded-full border border-white/15 bg-white/15 px-3 py-1.5 text-xs font-medium text-white hover:border-white/30 hover:bg-white/20"
                              >
                                {action}
                              </button>
                            ))}
                          </div>
                        </div>
                      ) : (
                        <div className="flex items-center justify-between gap-4">
                          <p className="text-sm text-white/70">
                            Run AI analysis for this topic when you want a fresh summary.
                          </p>
                          <Button
                            variant="secondary"
                            size="sm"
                            onClick={() => fetchCategoryInsight(category.key)}
                            className="border-white/15 bg-white/15 text-white hover:bg-white/20"
                          >
                            <BrainCircuit className="h-4 w-4" />
                            Analyze
                          </Button>
                        </div>
                      )}
                    </div>
                  </Collapsible.Content>
                </div>
              </Collapsible.Root>
            );
          })}
        </div>

        {selectedAction && (
          <div className="mt-4 rounded-2xl border border-white/15 bg-white/10 p-4 text-sm text-white/70">
            <span className="font-medium text-white">Suggested next move:</span> {selectedAction}
          </div>
        )}

        {forecast && (
          <div className="mt-4 rounded-2xl border border-white/15 bg-white/10 p-4">
            <div className="flex items-center gap-2">
              <BrainCircuit className="h-4 w-4 text-white/80" />
              <p className="text-sm font-medium text-white">AI forecast</p>
            </div>
            <p className="mt-2 text-sm leading-6 text-white/70">{forecast.headline}</p>
            <div className="mt-3 space-y-2">
              {forecast.bullets.map((bullet) => (
                <p key={bullet} className="text-sm text-white/70">
                  • {bullet}
                </p>
              ))}
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              {forecast.actions.map((action) => (
                <button
                  key={action}
                  onClick={() => setSelectedAction(action)}
                  className="rounded-full border border-white/15 bg-white/15 px-3 py-1.5 text-xs font-medium text-white hover:border-white/30 hover:bg-white/20"
                >
                  {action}
                </button>
              ))}
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}

MonitoringOverview.displayName = 'MonitoringOverview';

function MetricChartCard({ series }: { series: MetricSeries }) {
  const chartData = series.dataPoints.map((point) => ({
    label: formatChartTimestamp(point.timestamp),
    value: point.value,
  }));

  return (
    <ResponsiveContainer width="100%" height="100%">
      <LineChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        <CartesianGrid stroke="var(--border-default)" strokeDasharray="3 3" vertical={false} />
        <XAxis
          dataKey="label"
          minTickGap={24}
          tick={{ fill: 'var(--text-tertiary)', fontSize: 12 }}
          tickLine={false}
          axisLine={false}
        />
        <YAxis
          tick={{ fill: 'var(--text-tertiary)', fontSize: 12 }}
          tickLine={false}
          axisLine={false}
          width={48}
        />
        <Tooltip
          contentStyle={{
            backgroundColor: 'var(--background-secondary)',
            border: '1px solid var(--border-default)',
            borderRadius: '0.75rem',
            color: 'var(--text-primary)',
          }}
          formatter={(value) => [formatTooltipValue(value, series.unit), series.name]}
        />
        <Line
          type="monotone"
          dataKey="value"
          stroke={getSeriesColor(series.name)}
          strokeWidth={2.5}
          dot={false}
          activeDot={{ r: 4 }}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}

function getSeriesColor(name: string) {
  switch (name) {
    case 'CPU Utilization':
      return '#38bdf8';
    case 'Memory Utilization':
      return '#818cf8';
    case 'Request Count':
      return '#22c55e';
    case 'Error Rate':
      return '#ef4444';
    case 'Response Time':
      return '#f59e0b';
    default:
      return '#94a3b8';
  }
}

function formatChartTimestamp(timestamp: string) {
  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
}

function formatTooltipValue(
  value: number | string | readonly (string | number)[] | undefined,
  unit: string,
) {
  const rawValue = Array.isArray(value) ? value[0] : value;
  const numericValue = typeof rawValue === 'number' ? rawValue : Number(rawValue ?? 0);
  if (unit === '%') return `${numericValue.toFixed(2)}%`;
  if (unit === 'ms') return `${Math.round(numericValue)} ms`;
  if (unit === 'requests') return numericValue.toLocaleString();
  return numericValue.toFixed(2);
}

function getRelativeTime(dateString: string) {
  const date = new Date(dateString);
  if (Number.isNaN(date.getTime())) return 'just now';
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffMins = Math.floor(diffMs / 60000);
  const diffHours = Math.floor(diffMins / 60);
  const diffDays = Math.floor(diffHours / 24);

  if (diffMins < 1) return 'just now';
  if (diffMins < 60) return `${diffMins}m ago`;
  if (diffHours < 24) return `${diffHours}h ago`;
  if (diffDays < 7) return `${diffDays}d ago`;
  return date.toLocaleDateString();
}
