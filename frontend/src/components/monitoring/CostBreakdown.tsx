'use client';

import * as React from 'react';
import { Card } from '@/components/ui/card';
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip, Legend } from 'recharts';
import { TrendingUp, TrendingDown, DollarSign, AlertCircle } from 'lucide-react';
import type { CostSummary } from '@/types';
import { useTheme } from '@/contexts/ThemeContext';

interface CostBreakdownProps {
  envId: string;
}

const COLORS = [
  '#3b82f6', // blue
  '#8b5cf6', // purple
  '#10b981', // green
  '#f59e0b', // amber
  '#ef4444', // red
  '#06b6d4', // cyan
  '#ec4899', // pink
];

/**
 * Cost breakdown component for monitoring dashboard.
 * Displays cost summary with pie chart and service breakdown.
 * Requirements: 9.3
 */
export function CostBreakdown({ envId }: CostBreakdownProps) {
  const { theme } = useTheme();
  const isLightMode = theme === 'light';
  const [costs, setCosts] = React.useState<CostSummary | null>(null);
  const [isLoading, setIsLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    async function fetchCosts() {
      setIsLoading(true);
      setError(null);
      
      try {
        const res = await fetch(`/api/monitoring/costs?envId=${envId}`);
        
        if (!res.ok) {
          throw new Error('Failed to fetch costs');
        }
        
        const data = await res.json();
        setCosts(data);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load costs');
      } finally {
        setIsLoading(false);
      }
    }

    fetchCosts();
  }, [envId]);

  if (isLoading) {
    return (
      <Card padding="md" className="animate-pulse">
        <div className="space-y-4">
          <div className="h-6 w-32 bg-[var(--background-tertiary)] rounded" />
          <div className="h-10 w-24 bg-[var(--background-tertiary)] rounded" />
          <div className="flex gap-4">
            <div className="h-40 w-40 bg-[var(--background-tertiary)] rounded-full" />
            <div className="flex-1 space-y-3">
              {[...Array(4)].map((_, i) => (
                <div key={i} className="h-4 bg-[var(--background-tertiary)] rounded" />
              ))}
            </div>
          </div>
        </div>
      </Card>
    );
  }

  if (error) {
    return (
      <Card padding="md">
        <div className="flex flex-col items-center justify-center py-8 gap-3">
          <AlertCircle className="h-8 w-8 text-[var(--status-error)]" />
          <p className="text-sm text-[var(--text-secondary)]">{error}</p>
        </div>
      </Card>
    );
  }

  if (!costs) {
    return (
      <Card padding="md">
        <div className="flex flex-col items-center justify-center py-8">
          <p className="text-sm text-[var(--text-tertiary)]">No cost data available</p>
        </div>
      </Card>
    );
  }

  const chartData = costs.breakdown.map((item, index) => ({
    name: item.service,
    value: item.amount,
    percentage: item.percentage,
    color: COLORS[index % COLORS.length],
  }));

  const trendIsPositive = costs.trend > 0;

  return (
    <Card padding="md">
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="p-1.5 rounded-md bg-[var(--status-success-bg)]">
              <DollarSign className="h-4 w-4 text-[var(--status-success)]" />
            </div>
            <h3 className="text-lg font-medium text-[var(--text-primary)]">
              Cost Breakdown
            </h3>
          </div>
          <span className="text-xs text-[var(--text-tertiary)]">
            This month
          </span>
        </div>

        <div className="flex items-baseline gap-2">
          <span className="text-3xl font-bold text-[var(--text-primary)]">
            ${costs.currentMonth.toFixed(2)}
          </span>
          <div
            className={`flex items-center gap-1 text-xs ${
              trendIsPositive
                ? 'text-[var(--status-error)]'
                : 'text-[var(--status-success)]'
            }`}
          >
            {trendIsPositive ? (
              <TrendingUp className="h-3 w-3" />
            ) : (
              <TrendingDown className="h-3 w-3" />
            )}
            <span>{Math.abs(costs.trend).toFixed(1)}% vs last month</span>
          </div>
        </div>

        <div className="flex flex-col lg:flex-row gap-4 items-center">
          {/* Pie Chart */}
          <div className="h-40 w-40 flex-shrink-0">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={chartData}
                  cx="50%"
                  cy="50%"
                  innerRadius={35}
                  outerRadius={60}
                  paddingAngle={2}
                  dataKey="value"
                >
                  {chartData.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip
                  content={({ active, payload }) => {
                    if (active && payload && payload.length) {
                      const data = payload[0].payload;
                      return (
                        <div className={`rounded-lg p-2 shadow-lg ${
                          isLightMode 
                            ? 'bg-white border border-gray-200' 
                            : 'bg-[var(--background-primary)] border border-[var(--border-default)]'
                        }`}>
                          <p className="text-sm font-medium text-[var(--text-primary)]">
                            {data.name}
                          </p>
                          <p className="text-xs text-[var(--text-secondary)]">
                            ${data.value.toFixed(2)} ({data.percentage}%)
                          </p>
                        </div>
                      );
                    }
                    return null;
                  }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>

          {/* Service breakdown list */}
          <div className="flex-1 w-full space-y-2">
            {costs.breakdown.slice(0, 5).map((item, index) => (
              <div key={item.service} className="space-y-1">
                <div className="flex items-center justify-between text-sm">
                  <div className="flex items-center gap-2">
                    <div
                      className="h-2.5 w-2.5 rounded-full"
                      style={{ backgroundColor: COLORS[index % COLORS.length] }}
                    />
                    <span className="text-[var(--text-secondary)]">
                      {item.service}
                    </span>
                  </div>
                  <span className="text-[var(--text-primary)] font-medium">
                    ${item.amount.toFixed(2)}
                  </span>
                </div>
                <div className="h-1.5 bg-[var(--background-tertiary)] rounded-full overflow-hidden">
                  <div
                    className="h-full rounded-full transition-all duration-500"
                    style={{
                      width: `${item.percentage}%`,
                      backgroundColor: COLORS[index % COLORS.length],
                    }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Previous month comparison */}
        <div className="pt-3 border-t border-[var(--border-default)]">
          <p className="text-xs text-[var(--text-tertiary)]">
            Previous month: ${costs.previousMonth.toFixed(2)}
          </p>
        </div>
      </div>
    </Card>
  );
}

CostBreakdown.displayName = 'CostBreakdown';
