'use client';

import * as React from 'react';
import { Card } from '@/components/ui/card';
import { cn } from '@/lib/utils';

export interface StatCardProps {
  title: string;
  value: string | number;
  change?: {
    value: number;
    trend: 'up' | 'down';
  };
  icon?: React.ReactNode;
  className?: string;
}

/**
 * Statistics card for dashboard metrics.
 * Shows title, large value, and optional trend indicator.
 * 
 * Accessibility features:
 * - Semantic structure with proper headings
 * - Screen reader friendly trend descriptions
 * - Icons hidden from screen readers
 * Requirements: 3.1, 13.4
 */
export function StatCard({ title, value, change, icon, className }: StatCardProps) {
  const trendDescription = change
    ? `${change.trend === 'up' ? 'Increased' : 'Decreased'} by ${Math.abs(change.value)}% compared to last period`
    : undefined;

  return (
    <Card 
      hover 
      padding="lg" 
      className={cn('relative overflow-hidden', className)}
      role="region"
      aria-label={`${title} statistic`}
    >
      <div className="flex items-start justify-between">
        <div className="space-y-2">
          <p className="text-sm font-medium text-[var(--text-secondary)]" id={`stat-${title.replace(/\s+/g, '-').toLowerCase()}`}>
            {title}
          </p>
          <p 
            className="text-3xl font-semibold text-[var(--text-primary)] tracking-tight"
            aria-labelledby={`stat-${title.replace(/\s+/g, '-').toLowerCase()}`}
          >
            {value}
          </p>
          {change && (
            <div className="flex items-center gap-1">
              <TrendIndicator trend={change.trend} />
              <span
                className={cn(
                  'text-sm font-medium',
                  change.trend === 'up'
                    ? 'text-[var(--status-success)]'
                    : 'text-[var(--status-error)]'
                )}
                aria-label={trendDescription}
              >
                {change.value > 0 ? '+' : ''}
                {change.value}%
              </span>
              <span className="text-xs text-[var(--text-tertiary)]" aria-hidden="true">
                vs last period
              </span>
            </div>
          )}
        </div>
        {icon && (
          <div 
            className="rounded-lg bg-[var(--background-tertiary)] p-2.5 text-[var(--text-secondary)]"
            aria-hidden="true"
          >
            {icon}
          </div>
        )}
      </div>
    </Card>
  );
}

function TrendIndicator({ trend }: { trend: 'up' | 'down' }) {
  if (trend === 'up') {
    return (
      <svg
        className="h-4 w-4 text-[var(--status-success)]"
        fill="none"
        viewBox="0 0 24 24"
        stroke="currentColor"
        strokeWidth={2}
        aria-hidden="true"
      >
        <path strokeLinecap="round" strokeLinejoin="round" d="M5 10l7-7m0 0l7 7m-7-7v18" />
      </svg>
    );
  }

  return (
    <svg
      className="h-4 w-4 text-[var(--status-error)]"
      fill="none"
      viewBox="0 0 24 24"
      stroke="currentColor"
      strokeWidth={2}
      aria-hidden="true"
    >
      <path strokeLinecap="round" strokeLinejoin="round" d="M19 14l-7 7m0 0l-7-7m7 7V3" />
    </svg>
  );
}

StatCard.displayName = 'StatCard';
