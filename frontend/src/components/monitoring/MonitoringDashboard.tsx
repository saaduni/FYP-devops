'use client';

import * as React from 'react';
import { useRouter, usePathname } from 'next/navigation';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';
import type { Environment, TimeRange } from '@/types';

// Local component imports
import { TimeRangePicker } from '@/components/monitoring/TimeRangePicker';
import { MetricsGrid } from '@/components/monitoring/MetricsGrid';
import { CostBreakdown } from '@/components/monitoring/CostBreakdown';
import { HealthIndicator } from '@/components/monitoring/HealthIndicator';
import { AIRecommendationsPanel } from '@/components/monitoring/AIRecommendationsPanel';
import { IncidentsPanel } from '@/components/monitoring/IncidentsPanel';

interface EnvironmentWithApp extends Environment {
  appId: string;
  appName: string;
}

interface MonitoringDashboardProps {
  environments: EnvironmentWithApp[];
}

/**
 * Main monitoring dashboard component.
 * Handles environment selection and time range filtering.
 * Fully responsive layout with real data fetching.
 * Requirements: 9.1, 9.2, 9.3, 9.4, 9.5, 9.6
 */
export function MonitoringDashboard({ environments }: MonitoringDashboardProps) {
  const router = useRouter();
  const pathname = usePathname();
  
  const [selectedEnvId, setSelectedEnvId] = React.useState<string>(
    environments[0]?.envId || ''
  );
  const [timeRange, setTimeRange] = React.useState<TimeRange>('24h');

  const selectedEnv = environments.find(env => env.envId === selectedEnvId);

  // Handle environment change - update URL for deep linking
  const handleEnvChange = (envId: string) => {
    setSelectedEnvId(envId);
    // Update URL without full page reload for better UX
    const newPath = `/monitoring/${envId}`;
    if (pathname !== newPath) {
      router.push(newPath, { scroll: false });
    }
  };

  if (environments.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-16 text-center">
        <div className="rounded-full bg-[var(--background-tertiary)] p-4 mb-4">
          <svg
            className="h-8 w-8 text-[var(--text-tertiary)]"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            aria-hidden="true"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={1.5}
              d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"
            />
          </svg>
        </div>
        <h3 className="text-lg font-medium text-[var(--text-primary)] mb-2">
          No environments to monitor
        </h3>
        <p className="text-sm text-[var(--text-secondary)] max-w-md">
          Create an application with environments to start monitoring metrics, costs, and health.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Environment Selector and Time Range - Responsive */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        {/* Environment Tabs - Scrollable on mobile */}
        <div className="overflow-x-auto -mx-4 px-4 lg:mx-0 lg:px-0">
          <Tabs value={selectedEnvId} onValueChange={handleEnvChange}>
            <TabsList className="inline-flex min-w-max">
              {environments.map(env => (
                <TabsTrigger 
                  key={env.envId} 
                  value={env.envId}
                  className="whitespace-nowrap"
                >
                  <span className="flex items-center gap-2">
                    <EnvironmentStatusDot status={env.status} />
                    <span className="hidden sm:inline">{env.appName}</span>
                    <span className="hidden sm:inline text-[var(--text-tertiary)]">/</span>
                    <span>{env.name}</span>
                  </span>
                </TabsTrigger>
              ))}
            </TabsList>
          </Tabs>
        </div>

        {/* Time Range Picker */}
        <div className="flex-shrink-0">
          <TimeRangePicker value={timeRange} onChange={setTimeRange} />
        </div>
      </div>

      {selectedEnv && (
        <div className="space-y-6">
          {/* Metrics Grid - Full width, responsive columns */}
          <section aria-label="Resource Metrics">
            <MetricsGrid envId={selectedEnvId} timeRange={timeRange} />
          </section>

          {/* Cost and Health Row - Stack on mobile, side by side on desktop */}
          <section 
            aria-label="Cost and Health Overview"
            className="grid grid-cols-1 lg:grid-cols-2 gap-6"
          >
            <CostBreakdown envId={selectedEnvId} />
            <HealthIndicator envId={selectedEnvId} />
          </section>

          {/* Incidents Panel */}
          <section aria-label="Active Incidents">
            <IncidentsPanel envId={selectedEnvId} />
          </section>

          {/* AI Recommendations - Full width */}
          <section aria-label="AI Recommendations">
            <AIRecommendationsPanel envId={selectedEnvId} />
          </section>
        </div>
      )}
    </div>
  );
}

function EnvironmentStatusDot({ status }: { status: Environment['status'] }) {
  const statusColors: Record<Environment['status'], string> = {
    active: 'bg-[var(--status-success)]',
    deploying: 'bg-[var(--status-info)]',
    failed: 'bg-[var(--status-error)]',
    stopped: 'bg-[var(--status-neutral)]',
    pending_approval: 'bg-amber-500',
  };

  const statusLabels: Record<Environment['status'], string> = {
    active: 'Active',
    deploying: 'Deploying',
    failed: 'Failed',
    stopped: 'Stopped',
    pending_approval: 'Awaiting Approval',
  };

  return (
    <span
      className={`h-2 w-2 rounded-full ${statusColors[status]}`}
      aria-label={`Status: ${statusLabels[status]}`}
      role="img"
    />
  );
}

MonitoringDashboard.displayName = 'MonitoringDashboard';
