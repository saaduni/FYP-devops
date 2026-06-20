"use client";

import * as React from "react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import {
  Activity,
  Cpu,
  HardDrive,
  Globe,
  AlertCircle,
  RefreshCw,
  DollarSign,
  CheckCircle2,
  ExternalLink,
  Loader2,
  XCircle,
} from "lucide-react";
import type { DisplayState } from "@/lib/deployment-truth";
import type { MetricSeries, TimeRange } from "@/types";
import { useApplicationEvents, type ApplicationEventMessage } from "@/hooks";
import {
  LineChart,
  Line,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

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
  series: MetricSeries[];
}

interface DeploymentInfo {
  deployment_id?: string;
  deploymentId?: string;
  app_id?: string;
  appName?: string;
  url?: string;
  status?: string;
}

interface ApplicationMonitoringTabProps {
  appId: string;
  /**
   * Canonical display state. Authoritative source for the three-state
   * availability (``available`` / ``pending`` / ``unavailable``) that
   * drives the tab's empty / loading / error branches. Passing it avoids
   * the tab guessing from a stale deployments list.
   */
  display?: DisplayState;
}

/**
 * Monitoring tab embedded in the application detail page.
 * Fetches real CloudWatch metrics from the latest succeeded deployment.
 * No mock data.
 */
export function ApplicationMonitoringTab({
  appId,
  display,
}: ApplicationMonitoringTabProps) {
  const timeRanges: TimeRange[] = ["1h", "6h", "24h", "7d"];
  const [deployments, setDeployments] = React.useState<DeploymentInfo[]>([]);
  const [selectedDeployment, setSelectedDeployment] =
    React.useState<string>("");
  const [timeRange, setTimeRange] = React.useState<TimeRange>("24h");
  const [metrics, setMetrics] = React.useState<MetricsData | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = React.useState<string | null>(null);

  const fetchDeployments = React.useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(
        `/api/applications/${appId}/deployments?limit=20`,
        {
          cache: "no-store",
        },
      );
      if (res.ok) {
        const data = await res.json();
        const list = Array.isArray(data?.deployments) ? data.deployments : [];
        const succeeded = list.filter(
          (d: DeploymentInfo & { status?: string; url?: string }) =>
            (d.status === "succeeded" || d.status === "completed") && d.url,
        );
        setDeployments(succeeded);
        if (succeeded.length > 0 && !selectedDeployment) {
          const firstId =
            succeeded[0].deployment_id || succeeded[0].deploymentId || "";
          setSelectedDeployment(firstId);
        }
      } else {
        setDeployments([]);
      }
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  }, [appId, selectedDeployment]);

  // Fetch succeeded deployments for this app
  React.useEffect(() => {
    fetchDeployments();
  }, [fetchDeployments]);

  // Fetch metrics for the selected deployment
  const fetchMetrics = React.useCallback(
    async (depId: string, range: TimeRange) => {
      if (!depId) return;
      setLoading(true);
      setError(null);
      try {
        const res = await fetch(
          `/api/monitoring/metrics?envId=${encodeURIComponent(depId)}&timeRange=${encodeURIComponent(range)}`,
          {
            cache: "no-store",
          },
        );

        if (!res.ok) throw new Error("Failed to fetch metrics");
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
          series: Array.isArray(data.series) ? data.series : [],
        });
        setLastUpdated(new Date().toISOString());
      } catch (e: unknown) {
        setError(e instanceof Error ? e.message : "Failed to fetch metrics");
        setMetrics(null);
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  React.useEffect(() => {
    if (selectedDeployment) {
      fetchMetrics(selectedDeployment, timeRange);
    }
  }, [selectedDeployment, timeRange, fetchMetrics]);

  const handleApplicationEvent = React.useCallback(
    (event: ApplicationEventMessage) => {
      if (!event?.type) return;
      if (
        event.type === "app_deployment_started" ||
        event.type === "app_deployment_completed"
      ) {
        void fetchDeployments();
        if (selectedDeployment) {
          void fetchMetrics(selectedDeployment, timeRange);
        }
      }
    },
    [fetchDeployments, fetchMetrics, selectedDeployment, timeRange],
  );

  useApplicationEvents({
    appId,
    onEvent: handleApplicationEvent,
  });

  // Auto-refresh every 30s
  React.useEffect(() => {
    if (!selectedDeployment) return;
    const interval = setInterval(() => {
      fetchMetrics(selectedDeployment, timeRange);
    }, 30000);
    return () => clearInterval(interval);
  }, [selectedDeployment, timeRange, fetchMetrics]);

  const selected = deployments.find(
    (d) => (d.deployment_id || d.deploymentId) === selectedDeployment,
  );
  const chartSeries = metrics?.series ?? [];
  const hasChartData = chartSeries.some(
    (series) => series.dataPoints.length > 0,
  );

  // Short-circuit on the three canonical availability states BEFORE any
  // network branches so the user never sees an indefinite spinner.
  //   - `unavailable` (never deployed OR only-failed app)  -> empty state
  //   - `pending`     (deployment in flight)               -> in-flight state
  //   - `available`   (production is live)                 -> metrics path
  const availability = display?.monitoringStatus;

  if (
    availability === "unavailable" ||
    (deployments.length === 0 && !loading && !error)
  ) {
    const failedOnly = display?.hasFailureBadge && !display.hasActiveDeployment;
    return (
      <div className="flex flex-col items-center justify-center py-16 text-center">
        <div className="rounded-full bg-[var(--background-tertiary)] p-4 mb-4">
          {failedOnly ? (
            <XCircle className="h-8 w-8 text-[var(--status-error)]" />
          ) : (
            <Activity className="h-8 w-8 text-[var(--text-tertiary)]" />
          )}
        </div>
        <h3 className="text-lg font-medium text-[var(--text-primary)] mb-2">
          {failedOnly
            ? "No running production to monitor"
            : "No deployments to monitor"}
        </h3>
        <p className="text-sm text-[var(--text-secondary)] max-w-md">
          {failedOnly
            ? "Your latest deployment failed. Retry the deployment to bring monitoring online."
            : "Deploy your application to start monitoring CPU, memory, and health metrics from your AWS account."}
        </p>
      </div>
    );
  }

  if (availability === "pending" && deployments.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-16 text-center">
        <Loader2 className="h-8 w-8 text-[var(--accent-blue)] animate-spin mb-3" />
        <h3 className="text-lg font-medium text-[var(--text-primary)] mb-2">
          Waiting for deployment to come online
        </h3>
        <p className="text-sm text-[var(--text-secondary)] max-w-md">
          Monitoring data will appear a few minutes after the deployment reports
          healthy. This page refreshes automatically.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Deployment Selector */}
      {deployments.length > 1 && (
        <div className="flex flex-wrap items-center gap-2">
          {deployments.map((dep) => {
            const depId = dep.deployment_id || dep.deploymentId || "";
            const isSelected = depId === selectedDeployment;
            return (
              <button
                key={depId}
                onClick={() => setSelectedDeployment(depId)}
                className={`
                  flex items-center gap-2 px-4 py-2 rounded-lg border text-sm font-medium transition-all
                  ${
                    isSelected
                      ? "bg-[var(--accent-purple)]/10 border-[var(--accent-purple)]/40 text-[var(--accent-purple)]"
                      : "bg-[var(--background-secondary)] border-[var(--border-default)] text-[var(--text-secondary)] hover:border-[var(--border-hover)]"
                  }
                `}
              >
                <div className="w-2 h-2 rounded-full bg-emerald-400" />
                {dep.appName || `Deployment ${depId.slice(0, 8)}`}
              </button>
            );
          })}
        </div>
      )}

      {/* Selected deployment info */}
      {selected && (
        <Card
          padding="lg"
          className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between"
        >
          <div className="flex items-start gap-3">
            <CheckCircle2 className="h-5 w-5 text-emerald-400 mt-0.5" />
            <div>
              <h3 className="text-sm font-medium text-[var(--text-primary)]">
                {selected.appName || "Application"}
              </h3>
              {selected.url && (
                <a
                  href={selected.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-xs text-[var(--accent-blue)] hover:underline flex items-center gap-1 mt-0.5"
                >
                  {selected.url.replace(/^https?:\/\//, "")}
                  <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
          </div>

          <div className="flex flex-col gap-3 lg:items-end">
            <div className="flex flex-wrap items-center gap-2">
              {timeRanges.map((range) => (
                <button
                  key={range}
                  onClick={() => setTimeRange(range)}
                  className={`
                    rounded-md border px-3 py-1.5 text-xs font-medium transition-colors
                    ${
                      timeRange === range
                        ? "border-[var(--accent-blue)] bg-[var(--accent-blue)]/10 text-[var(--accent-blue)]"
                        : "border-[var(--border-default)] bg-[var(--background-secondary)] text-[var(--text-secondary)] hover:border-[var(--border-hover)] hover:text-[var(--text-primary)]"
                    }
                  `}
                >
                  {range}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-3">
              {lastUpdated && !loading && (
                <p className="text-xs text-[var(--text-tertiary)]">
                  Updated {new Date(lastUpdated).toLocaleTimeString()}
                </p>
              )}
              <Button
                variant="secondary"
                size="sm"
                onClick={() => fetchMetrics(selectedDeployment, timeRange)}
                disabled={loading}
              >
                <RefreshCw
                  className={`h-4 w-4 ${loading ? "animate-spin" : ""}`}
                />
                Refresh
              </Button>
            </div>
          </div>
        </Card>
      )}

      {/* Metrics Grid */}
      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {[...Array(4)].map((_, i) => (
            <Card key={i} padding="lg" className="h-32 animate-pulse">
              <div className="h-4 w-20 bg-[var(--background-tertiary)] rounded mb-3" />
              <div className="h-8 w-16 bg-[var(--background-tertiary)] rounded" />
            </Card>
          ))}
        </div>
      ) : error ? (
        <Card padding="lg" className="text-center py-8">
          <AlertCircle className="h-8 w-8 text-amber-400 mx-auto mb-3" />
          <p className="text-sm text-[var(--text-secondary)]">{error}</p>
          <p className="text-xs text-[var(--text-tertiary)] mt-1">
            CloudWatch metrics may take a few minutes to populate after
            deployment.
          </p>
        </Card>
      ) : metrics ? (
        <div className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            <MetricCard
              title="CPU Usage (avg)"
              value={`${metrics.cpuAvg.toFixed(1)}%`}
              subtitle={`P95: ${metrics.cpuP95.toFixed(1)}%`}
              icon={<Cpu className="h-5 w-5" />}
              iconColor="text-[var(--accent-purple)]"
              barValue={metrics.cpuAvg}
            />

            <MetricCard
              title="Memory Usage (avg)"
              value={`${metrics.memoryAvg.toFixed(1)}%`}
              icon={<HardDrive className="h-5 w-5" />}
              iconColor="text-[var(--accent-blue)]"
              barValue={metrics.memoryAvg}
            />

            <MetricCard
              title="Requests"
              value={metrics.requests.toLocaleString()}
              subtitle={`Window: ${timeRange}`}
              icon={<Globe className="h-5 w-5" />}
              iconColor="text-emerald-400"
            />

            <MetricCard
              title="Error Rate"
              value={`${metrics.errorRate.toFixed(2)}%`}
              subtitle="HTTP 5xx responses"
              icon={<AlertCircle className="h-5 w-5" />}
              iconColor="text-red-400"
            />
          </div>

          {hasChartData ? (
            <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
              {chartSeries.map((series) => (
                <MetricChartCard key={series.name} series={series} />
              ))}
            </div>
          ) : (
            <Card padding="lg" className="text-center py-10">
              <Activity className="h-8 w-8 text-[var(--text-tertiary)] mx-auto mb-3" />
              <p className="text-sm text-[var(--text-secondary)]">
                No time-series datapoints are available yet for this deployment.
              </p>
              <p className="text-xs text-[var(--text-tertiary)] mt-1">
                CloudWatch charts populate after the service receives traffic
                and publishes metrics.
              </p>
            </Card>
          )}
        </div>
      ) : null}

      {/* Cost Card — respects the canonical costStatus so we never show a
          bogus "$0.00" when AWS Cost Explorer hasn't populated data yet. */}
      {metrics && display?.costStatus !== "unavailable" && (
        <Card padding="lg">
          <div className="flex items-center gap-3">
            <div className="rounded-lg bg-[var(--background-tertiary)] p-2.5">
              <DollarSign className="h-5 w-5 text-emerald-400" />
            </div>
            <div>
              <p className="text-sm font-medium text-[var(--text-secondary)]">
                Estimated Cost
              </p>
              {display?.costStatus === "pending" ? (
                <>
                  <p className="text-sm text-[var(--text-tertiary)] italic flex items-center gap-2 mt-1">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    Awaiting first AWS Cost Explorer report
                  </p>
                  <p className="text-xs text-[var(--text-tertiary)] mt-0.5">
                    Cost data typically appears 6–24 hours after first
                    deployment.
                  </p>
                </>
              ) : (
                <>
                  <p className="text-2xl font-semibold text-[var(--text-primary)] tracking-tight">
                    ${metrics.costUsd.toFixed(2)}
                  </p>
                  <p className="text-xs text-[var(--text-tertiary)]">
                    Current month estimate from AWS Cost Explorer
                  </p>
                </>
              )}
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}

function MetricCard({
  title,
  value,
  subtitle,
  icon,
  iconColor,
  barValue,
}: {
  title: string;
  value: string;
  subtitle?: string;
  icon: React.ReactNode;
  iconColor: string;
  barValue?: number;
}) {
  return (
    <Card hover padding="lg" className="relative overflow-hidden">
      <div className="flex items-start justify-between">
        <div className="space-y-2">
          <p className="text-sm font-medium text-[var(--text-secondary)]">
            {title}
          </p>
          <p className="text-3xl font-semibold text-[var(--text-primary)] tracking-tight">
            {value}
          </p>
          {subtitle && (
            <p className="text-xs text-[var(--text-tertiary)]">{subtitle}</p>
          )}
        </div>
        <div
          className={`rounded-lg bg-[var(--background-tertiary)] p-2.5 ${iconColor}`}
        >
          {icon}
        </div>
      </div>
      {barValue !== undefined && (
        <div className="mt-3 w-full h-1.5 rounded-full bg-[var(--background-tertiary)] overflow-hidden">
          <div
            className="h-full rounded-full transition-all duration-700"
            style={{
              width: `${Math.min(barValue, 100)}%`,
              backgroundColor:
                barValue > 80
                  ? "#ef4444"
                  : barValue > 50
                    ? "#f59e0b"
                    : "#10b981",
            }}
          />
        </div>
      )}
    </Card>
  );
}

ApplicationMonitoringTab.displayName = "ApplicationMonitoringTab";

function MetricChartCard({ series }: { series: MetricSeries }) {
  const chartData = series.dataPoints.map((point) => ({
    label: formatChartTimestamp(point.timestamp),
    value: point.value,
  }));

  return (
    <Card padding="lg" className="overflow-hidden">
      <div className="flex items-start justify-between gap-3 mb-4">
        <div>
          <p className="text-sm font-medium text-[var(--text-primary)]">
            {series.name}
          </p>
          <p className="text-xs text-[var(--text-tertiary)]">
            Unit: {series.unit}
          </p>
        </div>
        <p className="text-xs text-[var(--text-tertiary)]">
          {series.dataPoints.length} points
        </p>
      </div>

      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart
            data={chartData}
            margin={{ top: 8, right: 8, left: 0, bottom: 0 }}
          >
            <CartesianGrid
              stroke="var(--border-default)"
              strokeDasharray="3 3"
              vertical={false}
            />
            <XAxis
              dataKey="label"
              minTickGap={24}
              tick={{ fill: "var(--text-tertiary)", fontSize: 12 }}
              tickLine={false}
              axisLine={false}
            />
            <YAxis
              tick={{ fill: "var(--text-tertiary)", fontSize: 12 }}
              tickLine={false}
              axisLine={false}
              width={48}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "var(--background-secondary)",
                border: "1px solid var(--border-default)",
                borderRadius: "0.75rem",
                color: "var(--text-primary)",
              }}
              formatter={(value) => [
                formatTooltipValue(value, series.unit),
                series.name,
              ]}
            />
            <Line
              type="monotone"
              dataKey="value"
              stroke={getSeriesColor(series.name)}
              strokeWidth={2}
              dot={false}
              activeDot={{ r: 4 }}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Card>
  );
}

function getSeriesColor(name: string) {
  switch (name) {
    case "CPU Utilization":
      return "#8b5cf6";
    case "Memory Utilization":
      return "#3b82f6";
    case "Request Count":
      return "#10b981";
    case "Error Rate":
      return "#ef4444";
    case "Response Time":
      return "#f59e0b";
    default:
      return "#94a3b8";
  }
}

function formatChartTimestamp(timestamp: string) {
  const date = new Date(timestamp);
  return date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

function formatTooltipValue(
  value: number | string | readonly (string | number)[] | undefined,
  unit: string,
) {
  const rawValue = Array.isArray(value) ? value[0] : value;
  const numericValue =
    typeof rawValue === "number" ? rawValue : Number(rawValue ?? 0);
  if (unit === "%") {
    return `${numericValue.toFixed(2)}%`;
  }
  if (unit === "ms") {
    return `${Math.round(numericValue)} ms`;
  }
  if (unit === "requests") {
    return numericValue.toLocaleString();
  }
  return numericValue.toFixed(2);
}
