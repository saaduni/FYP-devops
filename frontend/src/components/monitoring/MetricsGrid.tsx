'use client';

import * as React from 'react';
import { Card } from '@/components/ui/card';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Area,
  AreaChart,
} from 'recharts';
import { TrendingUp, TrendingDown, Minus, Activity, Cpu, HardDrive, Zap, AlertCircle } from 'lucide-react';
import type { TimeRange, MetricsSummary, MetricSeries } from '@/types';
import { useTheme } from '@/contexts/ThemeContext';

interface MetricsGridProps {
  envId: string;
  timeRange: TimeRange;
}

interface MetricCardProps {
  title: string;
  value: string;
  unit?: string;
  trend?: number;
  trendLabel?: string;
  icon: React.ReactNode;
  chartData?: { timestamp: string; value: number }[];
  color: string;
  isLoading?: boolean;
  isLightMode?: boolean;
}

function MetricCard({
  title,
  value,
  unit,
  trend,
  trendLabel,
  icon,
  chartData,
  color,
  isLoading,
  isLightMode,
}: MetricCardProps) {
  const getTrendIcon = () => {
    if (trend === undefined || trend === 0) return <Minus className="h-3 w-3" />;
    return trend > 0 ? (
      <TrendingUp className="h-3 w-3" />
    ) : (
      <TrendingDown className="h-3 w-3" />
    );
  };

  const getTrendColor = () => {
    if (trend === undefined || trend === 0) return 'text-[var(--text-tertiary)]';
    // For error rate, down is good. For others, context matters
    if (title.toLowerCase().includes('error')) {
      return trend < 0 ? 'text-[var(--status-success)]' : 'text-[var(--status-error)]';
    }
    return trend > 0 ? 'text-[var(--status-warning)]' : 'text-[var(--status-success)]';
  };

  if (isLoading) {
    return (
      <Card padding="md" className="animate-pulse">
        <div className="space-y-3">
          <div className="h-4 w-24 bg-[var(--background-tertiary)] rounded" />
          <div className="h-8 w-20 bg-[var(--background-tertiary)] rounded" />
          <div className="h-16 bg-[var(--background-tertiary)] rounded" />
        </div>
      </Card>
    );
  }

  return (
    <Card padding="md" hover className="overflow-hidden">
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div
              className="p-1.5 rounded-md"
              style={{ backgroundColor: `${color}20` }}
            >
              <span style={{ color }}>{icon}</span>
            </div>
            <span className="text-sm font-medium text-[var(--text-secondary)]">
              {title}
            </span>
          </div>
        </div>

        <div className="flex items-baseline gap-1">
          <span className="text-2xl font-bold text-[var(--text-primary)]">
            {value}
          </span>
          {unit && (
            <span className="text-sm text-[var(--text-tertiary)]">{unit}</span>
          )}
        </div>

        {chartData && chartData.length > 0 && (
          <div className="h-16 -mx-2">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <defs>
                  <linearGradient id={`gradient-${title}`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor={color} stopOpacity={isLightMode ? 0.2 : 0.3} />
                    <stop offset="100%" stopColor={color} stopOpacity={0} />
                  </linearGradient>
                </defs>
                <Area
                  type="monotone"
                  dataKey="value"
                  stroke={color}
                  strokeWidth={1.5}
                  fill={`url(#gradient-${title})`}
                  dot={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}

        {trend !== undefined && (
          <div className={`flex items-center gap-1 text-xs ${getTrendColor()}`}>
            {getTrendIcon()}
            <span>
              {Math.abs(trend).toFixed(1)}% {trendLabel || 'vs last period'}
            </span>
          </div>
        )}
      </div>
    </Card>
  );
}

/**
 * Grid of metric charts for monitoring dashboard.
 * Fetches real metrics data and displays interactive charts.
 * Requirements: 9.2
 */
export function MetricsGrid({ envId, timeRange }: MetricsGridProps) {
  const { theme } = useTheme();
  const isLightMode = theme === 'light';
  const [metrics, setMetrics] = React.useState<MetricsSummary | null>(null);
  const [series, setSeries] = React.useState<MetricSeries[]>([]);
  const [isLoading, setIsLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    async function fetchMetrics() {
      setIsLoading(true);
      setError(null);
      
      try {
        // Fetch metrics summary
        const metricsRes = await fetch(
          `/api/monitoring/metrics?envId=${envId}&timeRange=${timeRange}`
        );
        
        if (!metricsRes.ok) {
          throw new Error('Failed to fetch metrics');
        }
        
        const metricsData = await metricsRes.json();
        setMetrics(metricsData.summary);
        setSeries(metricsData.series || []);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load metrics');
      } finally {
        setIsLoading(false);
      }
    }

    fetchMetrics();
  }, [envId, timeRange]);

  const getSeriesData = (name: string) => {
    const found = series.find(s => s.name === name);
    return found?.dataPoints || [];
  };

  // Calculate trends from series data
  const calculateTrend = (data: { value: number }[]) => {
    if (data.length < 2) return 0;
    const recent = data.slice(-Math.floor(data.length / 2));
    const older = data.slice(0, Math.floor(data.length / 2));
    const recentAvg = recent.reduce((a, b) => a + b.value, 0) / recent.length;
    const olderAvg = older.reduce((a, b) => a + b.value, 0) / older.length;
    if (olderAvg === 0) return 0;
    return ((recentAvg - olderAvg) / olderAvg) * 100;
  };

  if (error) {
    return (
      <Card padding="lg" className="text-center">
        <div className="flex flex-col items-center gap-3 py-8">
          <AlertCircle className="h-8 w-8 text-[var(--status-error)]" />
          <p className="text-[var(--text-secondary)]">{error}</p>
        </div>
      </Card>
    );
  }

  const cpuData = getSeriesData('CPU Utilization');
  const memoryData = getSeriesData('Memory Utilization');
  const requestData = getSeriesData('Request Count');
  const errorData = getSeriesData('Error Rate');
  const responseData = getSeriesData('Response Time');

  const metricCards = [
    {
      title: 'CPU Usage',
      value: metrics?.cpuAvg?.toFixed(1) || '0',
      unit: '%',
      trend: calculateTrend(cpuData),
      icon: <Cpu className="h-4 w-4" />,
      chartData: cpuData,
      color: '#3b82f6',
    },
    {
      title: 'Memory Usage',
      value: metrics?.memoryAvg?.toFixed(1) || '0',
      unit: '%',
      trend: calculateTrend(memoryData),
      icon: <HardDrive className="h-4 w-4" />,
      chartData: memoryData,
      color: '#8b5cf6',
    },
    {
      title: 'Requests',
      value: metrics?.requests
        ? metrics.requests >= 1000000
          ? `${(metrics.requests / 1000000).toFixed(1)}M`
          : metrics.requests >= 1000
          ? `${(metrics.requests / 1000).toFixed(1)}K`
          : metrics.requests.toString()
        : '0',
      unit: '',
      trend: calculateTrend(requestData),
      icon: <Activity className="h-4 w-4" />,
      chartData: requestData,
      color: '#10b981',
    },
    {
      title: 'Error Rate',
      value: metrics?.errorRate?.toFixed(2) || '0',
      unit: '%',
      trend: calculateTrend(errorData),
      icon: <AlertCircle className="h-4 w-4" />,
      chartData: errorData,
      color: '#ef4444',
    },
    {
      title: 'Response Time (P95)',
      value: responseData.length > 0
        ? Math.round(responseData[responseData.length - 1]?.value || 0).toString()
        : metrics?.cpuP95?.toFixed(0) || '0',
      unit: 'ms',
      trend: calculateTrend(responseData),
      icon: <Zap className="h-4 w-4" />,
      chartData: responseData,
      color: '#f59e0b',
    },
  ];

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-4">
      {metricCards.map(metric => (
        <MetricCard
          key={metric.title}
          {...metric}
          isLoading={isLoading}
          isLightMode={isLightMode}
        />
      ))}
    </div>
  );
}

MetricsGrid.displayName = 'MetricsGrid';
