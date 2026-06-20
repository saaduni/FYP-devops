'use client';

import * as React from 'react';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { 
  AlertTriangle, 
  AlertCircle, 
  Clock, 
  CheckCircle2,
  ChevronRight,
  Bell
} from 'lucide-react';
import type { Incident } from '@/types';

interface IncidentsPanelProps {
  envId: string;
}

const severityConfig: Record<
  Incident['severity'],
  { variant: 'success' | 'warning' | 'error' | 'info'; icon: React.ReactNode }
> = {
  low: {
    variant: 'info',
    icon: <AlertCircle className="h-4 w-4" />,
  },
  medium: {
    variant: 'warning',
    icon: <AlertTriangle className="h-4 w-4" />,
  },
  high: {
    variant: 'error',
    icon: <AlertTriangle className="h-4 w-4" />,
  },
  critical: {
    variant: 'error',
    icon: <AlertCircle className="h-4 w-4" />,
  },
};

const statusConfig: Record<
  Incident['status'],
  { label: string; color: string }
> = {
  open: { label: 'Open', color: 'var(--status-error)' },
  investigating: { label: 'Investigating', color: 'var(--status-warning)' },
  resolved: { label: 'Resolved', color: 'var(--status-success)' },
};

function formatTimeAgo(timestamp: string): string {
  const date = new Date(timestamp);
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffMins = Math.floor(diffMs / (1000 * 60));
  const diffHours = Math.floor(diffMs / (1000 * 60 * 60));
  const diffDays = Math.floor(diffMs / (1000 * 60 * 60 * 24));

  if (diffMins < 60) {
    return `${diffMins}m ago`;
  } else if (diffHours < 24) {
    return `${diffHours}h ago`;
  } else {
    return `${diffDays}d ago`;
  }
}

/**
 * Incidents panel for monitoring dashboard.
 * Displays active and recent incidents for the environment.
 * Requirements: 9.4
 */
export function IncidentsPanel({ envId }: IncidentsPanelProps) {
  const [incidents, setIncidents] = React.useState<Incident[]>([]);
  const [isLoading, setIsLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [showResolved, setShowResolved] = React.useState(false);

  React.useEffect(() => {
    async function fetchIncidents() {
      setIsLoading(true);
      setError(null);
      
      try {
        const res = await fetch(`/api/monitoring/incidents?envId=${envId}`);
        
        if (!res.ok) {
          throw new Error('Failed to fetch incidents');
        }
        
        const data = await res.json();
        setIncidents(data);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load incidents');
      } finally {
        setIsLoading(false);
      }
    }

    fetchIncidents();
  }, [envId]);

  const activeIncidents = incidents.filter(i => i.status !== 'resolved');
  const resolvedIncidents = incidents.filter(i => i.status === 'resolved');
  const displayedIncidents = showResolved ? incidents : activeIncidents;

  // Sort by severity (critical first) then by date
  const sortedIncidents = [...displayedIncidents].sort((a, b) => {
    const severityOrder = { critical: 0, high: 1, medium: 2, low: 3 };
    if (a.status !== 'resolved' && b.status === 'resolved') return -1;
    if (a.status === 'resolved' && b.status !== 'resolved') return 1;
    if (severityOrder[a.severity] !== severityOrder[b.severity]) {
      return severityOrder[a.severity] - severityOrder[b.severity];
    }
    return new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime();
  });

  if (isLoading) {
    return (
      <Card padding="md" className="animate-pulse">
        <div className="space-y-4">
          <div className="h-6 w-32 bg-[var(--background-tertiary)] rounded" />
          {[...Array(2)].map((_, i) => (
            <div key={i} className="h-20 bg-[var(--background-tertiary)] rounded-lg" />
          ))}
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

  return (
    <Card padding="md">
      <div className="space-y-4">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div className="flex items-center gap-2">
            <div className="p-1.5 rounded-md bg-[var(--status-error-bg)]">
              <Bell className="h-4 w-4 text-[var(--status-error)]" />
            </div>
            <h3 className="text-lg font-medium text-[var(--text-primary)]">
              Incidents
            </h3>
          </div>
          <div className="flex items-center gap-2">
            {activeIncidents.length > 0 && (
              <Badge variant="error">
                {activeIncidents.length} Active
              </Badge>
            )}
            {resolvedIncidents.length > 0 && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setShowResolved(!showResolved)}
                className="text-xs"
              >
                {showResolved ? 'Hide' : 'Show'} resolved ({resolvedIncidents.length})
              </Button>
            )}
          </div>
        </div>

        {sortedIncidents.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-8 text-center">
            <div className="p-3 rounded-full bg-[var(--status-success-bg)] mb-3">
              <CheckCircle2 className="h-6 w-6 text-[var(--status-success)]" />
            </div>
            <p className="text-sm text-[var(--text-secondary)]">
              No active incidents
            </p>
            <p className="text-xs text-[var(--text-tertiary)] mt-1">
              All systems operating normally
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {sortedIncidents.map(incident => {
              const severity = severityConfig[incident.severity];
              const status = statusConfig[incident.status];
              const isResolved = incident.status === 'resolved';

              return (
                <div
                  key={incident.incidentId}
                  className={`p-4 rounded-lg border transition-colors ${
                    isResolved
                      ? 'bg-[var(--background-secondary)] border-[var(--border-default)] opacity-70'
                      : incident.severity === 'critical'
                      ? 'bg-[var(--status-error-bg)] border-[var(--status-error)]'
                      : 'bg-[var(--background-tertiary)] border-transparent'
                  }`}
                >
                  <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                    <div className="flex-1 min-w-0 space-y-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant={severity.variant} className="gap-1">
                          {severity.icon}
                          {incident.severity.charAt(0).toUpperCase() + incident.severity.slice(1)}
                        </Badge>
                        <span
                          className="text-xs font-medium px-2 py-0.5 rounded-full"
                          style={{
                            backgroundColor: `${status.color}20`,
                            color: status.color,
                          }}
                        >
                          {status.label}
                        </span>
                      </div>
                      <h4 className="font-medium text-[var(--text-primary)]">
                        {incident.title}
                      </h4>
                      <p className="text-sm text-[var(--text-secondary)] line-clamp-2">
                        {incident.description}
                      </p>
                      <div className="flex items-center gap-3 text-xs text-[var(--text-tertiary)]">
                        <span className="flex items-center gap-1">
                          <Clock className="h-3 w-3" />
                          {formatTimeAgo(incident.createdAt)}
                        </span>
                        {incident.resolvedAt && (
                          <span className="flex items-center gap-1">
                            <CheckCircle2 className="h-3 w-3" />
                            Resolved {formatTimeAgo(incident.resolvedAt)}
                          </span>
                        )}
                      </div>
                    </div>
                    {!isResolved && (
                      <Button
                        variant="secondary"
                        size="sm"
                        className="gap-1 flex-shrink-0"
                      >
                        View Details
                        <ChevronRight className="h-4 w-4" />
                      </Button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </Card>
  );
}

IncidentsPanel.displayName = 'IncidentsPanel';
