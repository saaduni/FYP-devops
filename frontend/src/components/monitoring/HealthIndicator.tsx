'use client';

import * as React from 'react';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { 
  CheckCircle2, 
  AlertTriangle, 
  XCircle, 
  RefreshCw,
  Server,
  Database,
  Globe,
  Layers,
  AlertCircle
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import type { ServiceHealth, ServiceHealthStatus } from '@/types';

interface HealthIndicatorProps {
  envId: string;
}

const statusConfig: Record<
  ServiceHealthStatus,
  { icon: React.ReactNode; variant: 'success' | 'warning' | 'error'; label: string }
> = {
  healthy: {
    icon: <CheckCircle2 className="h-4 w-4" />,
    variant: 'success',
    label: 'Healthy',
  },
  degraded: {
    icon: <AlertTriangle className="h-4 w-4" />,
    variant: 'warning',
    label: 'Degraded',
  },
  down: {
    icon: <XCircle className="h-4 w-4" />,
    variant: 'error',
    label: 'Down',
  },
};

const serviceIcons: Record<string, React.ReactNode> = {
  'API Gateway': <Globe className="h-4 w-4" />,
  'Web Servers': <Server className="h-4 w-4" />,
  'Database (Primary)': <Database className="h-4 w-4" />,
  'Database (Replica)': <Database className="h-4 w-4" />,
  'Cache Layer': <Layers className="h-4 w-4" />,
  'Message Queue': <Layers className="h-4 w-4" />,
  'CDN': <Globe className="h-4 w-4" />,
  'Payment Gateway': <Server className="h-4 w-4" />,
  'Analytics Pipeline': <Layers className="h-4 w-4" />,
};

function formatLastChecked(timestamp: string): string {
  const date = new Date(timestamp);
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffSecs = Math.floor(diffMs / 1000);
  const diffMins = Math.floor(diffSecs / 60);
  
  if (diffSecs < 60) {
    return `${diffSecs} seconds ago`;
  } else if (diffMins < 60) {
    return `${diffMins} minute${diffMins > 1 ? 's' : ''} ago`;
  } else {
    return date.toLocaleTimeString();
  }
}

/**
 * Service health indicator for monitoring dashboard.
 * Displays health status of all services with visual indicators.
 * Requirements: 9.4
 */
export function HealthIndicator({ envId }: HealthIndicatorProps) {
  const [services, setServices] = React.useState<ServiceHealth[]>([]);
  const [isLoading, setIsLoading] = React.useState(true);
  const [isRefreshing, setIsRefreshing] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = React.useState<Date | null>(null);

  const fetchHealth = React.useCallback(async (showRefreshing = false) => {
    if (showRefreshing) {
      setIsRefreshing(true);
    } else {
      setIsLoading(true);
    }
    setError(null);
    
    try {
      const res = await fetch(`/api/monitoring/health?envId=${envId}`);
      
      if (!res.ok) {
        throw new Error('Failed to fetch health status');
      }
      
      const data = await res.json();
      setServices(data);
      setLastUpdated(new Date());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load health status');
    } finally {
      setIsLoading(false);
      setIsRefreshing(false);
    }
  }, [envId]);

  React.useEffect(() => {
    fetchHealth();
    
    // Auto-refresh every 30 seconds
    const interval = setInterval(() => fetchHealth(true), 30000);
    return () => clearInterval(interval);
  }, [fetchHealth]);

  const healthySummary = services.filter(s => s.status === 'healthy').length;
  const degradedSummary = services.filter(s => s.status === 'degraded').length;
  const downSummary = services.filter(s => s.status === 'down').length;

  if (isLoading) {
    return (
      <Card padding="md" className="animate-pulse">
        <div className="space-y-4">
          <div className="h-6 w-32 bg-[var(--background-tertiary)] rounded" />
          <div className="grid grid-cols-2 gap-3">
            {[...Array(4)].map((_, i) => (
              <div key={i} className="h-14 bg-[var(--background-tertiary)] rounded-lg" />
            ))}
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
          <Button variant="secondary" size="sm" onClick={() => fetchHealth()}>
            Retry
          </Button>
        </div>
      </Card>
    );
  }

  return (
    <Card padding="md">
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="p-1.5 rounded-md bg-[var(--status-info-bg)]">
              <Server className="h-4 w-4 text-[var(--status-info)]" />
            </div>
            <h3 className="text-lg font-medium text-[var(--text-primary)]">
              Service Health
            </h3>
          </div>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => fetchHealth(true)}
            disabled={isRefreshing}
            className="gap-1.5"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? 'animate-spin' : ''}`} />
            <span className="sr-only sm:not-sr-only">Refresh</span>
          </Button>
        </div>

        {/* Summary badges */}
        <div className="flex flex-wrap gap-2">
          <Badge variant="success" className="gap-1">
            <CheckCircle2 className="h-3 w-3" />
            {healthySummary} Healthy
          </Badge>
          {degradedSummary > 0 && (
            <Badge variant="warning" className="gap-1">
              <AlertTriangle className="h-3 w-3" />
              {degradedSummary} Degraded
            </Badge>
          )}
          {downSummary > 0 && (
            <Badge variant="error" className="gap-1">
              <XCircle className="h-3 w-3" />
              {downSummary} Down
            </Badge>
          )}
        </div>

        {/* Services grid */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          {services.map(service => {
            const config = statusConfig[service.status];
            return (
              <div
                key={service.name}
                className="flex items-center justify-between p-3 bg-[var(--background-tertiary)] rounded-lg"
              >
                <div className="flex items-center gap-2 min-w-0">
                  <span className="text-[var(--text-tertiary)] flex-shrink-0">
                    {serviceIcons[service.name] || <Server className="h-4 w-4" />}
                  </span>
                  <span className="text-sm text-[var(--text-secondary)] truncate">
                    {service.name}
                  </span>
                </div>
                <Badge variant={config.variant} dot className="flex-shrink-0">
                  {config.label}
                </Badge>
              </div>
            );
          })}
        </div>

        {/* Last updated */}
        <div className="pt-2 border-t border-[var(--border-default)]">
          <p className="text-xs text-[var(--text-tertiary)]">
            Last checked: {lastUpdated ? formatLastChecked(lastUpdated.toISOString()) : 'Never'}
          </p>
        </div>
      </div>
    </Card>
  );
}

HealthIndicator.displayName = 'HealthIndicator';
