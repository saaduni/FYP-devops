'use client';

import * as React from 'react';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { AlertTriangle, RotateCcw, ChevronDown, ChevronUp, Globe, Server } from 'lucide-react';
import type { ComponentRun, ComponentStatus } from '@/types/deployment';

interface FullstackErrorSummaryProps {
  deploymentId: string;
  componentRuns: ComponentRun[];
  onRollbackAll?: () => void;
  onRollbackComponent?: (componentId: string) => void;
  onRedeployComponent?: (componentId: string) => void;
  loading?: boolean;
}

const STATUS_VARIANT: Record<ComponentStatus, 'success' | 'warning' | 'error' | 'info' | 'neutral'> = {
  pending: 'neutral',
  running: 'info',
  succeeded: 'success',
  failed: 'error',
  partial: 'warning',
  rolled_back: 'neutral',
  not_deployed: 'neutral',
};

export function FullstackErrorSummary({
  deploymentId,
  componentRuns,
  onRollbackAll,
  onRollbackComponent,
  onRedeployComponent,
  loading = false,
}: FullstackErrorSummaryProps) {
  const [expanded, setExpanded] = React.useState(true);

  const failedComponents = componentRuns.filter(
    c => c.status === 'failed' || c.status === 'partial'
  );
  const succeededComponents = componentRuns.filter(c => c.status === 'succeeded');
  const isPartial = failedComponents.length > 0 && succeededComponents.length > 0;
  const allFailed = failedComponents.length === componentRuns.length && componentRuns.length > 0;

  if (failedComponents.length === 0) return null;

  return (
    <Card padding="none" className="border-[var(--status-error)]/30">
      {/* Header */}
      <div className="flex items-start gap-4 p-4 border-b border-[var(--border-default)]">
        <div className="flex-shrink-0 w-10 h-10 rounded-full bg-[var(--status-error)]/10 flex items-center justify-center">
          <AlertTriangle className="h-5 w-5 text-[var(--status-error)]" />
        </div>
        <div className="flex-1 min-w-0">
          <h3 className="text-lg font-semibold text-[var(--status-error)]">
            {isPartial ? 'Partial Deployment Failure' : 'Deployment Failed'}
          </h3>
          <p className="text-sm text-[var(--text-secondary)] mt-1">
            {isPartial
              ? `${succeededComponents.length} component(s) succeeded, but ${failedComponents.length} failed. You can redeploy failed components individually.`
              : 'All components failed to deploy. You can rollback and try again.'}
          </p>
        </div>
        <button
          onClick={() => setExpanded(!expanded)}
          className="text-[var(--text-tertiary)] hover:text-[var(--text-secondary)]"
          aria-label={expanded ? 'Collapse' : 'Expand'}
        >
          {expanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        </button>
      </div>

      {expanded && (
        <>
          {/* Component Status Breakdown */}
          <div className="p-4 border-b border-[var(--border-default)] space-y-2">
            <h4 className="text-sm font-medium text-[var(--text-primary)] mb-3">
              Component Status
            </h4>
            {componentRuns.map(comp => (
              <div
                key={comp.componentId}
                className="flex items-center gap-3 py-2 px-3 rounded-lg bg-[var(--background-tertiary)]"
              >
                {comp.type === 'frontend' ? (
                  <Globe className="h-4 w-4 text-blue-500 shrink-0" />
                ) : (
                  <Server className="h-4 w-4 text-green-500 shrink-0" />
                )}
                <span className="text-sm font-medium flex-1">{comp.path}</span>
                <Badge variant={STATUS_VARIANT[comp.status] || 'neutral'}>
                  {comp.status}
                </Badge>
                {(comp.status === 'failed' || comp.status === 'partial') && comp.errorDetails && (
                  <span className="text-xs text-[var(--text-tertiary)] max-w-[200px] truncate" title={comp.errorDetails}>
                    {comp.errorDetails}
                  </span>
                )}
              </div>
            ))}
          </div>

          {/* Actions */}
          <div className="p-4">
            <div className="flex flex-wrap items-center gap-3">
              {onRollbackAll && (
                <Button
                  variant="danger"
                  size="sm"
                  onClick={onRollbackAll}
                  loading={loading}
                >
                  <RotateCcw className="h-4 w-4" />
                  Rollback All
                </Button>
              )}
              {failedComponents.map(comp => (
                <React.Fragment key={comp.componentId}>
                  {onRedeployComponent && (
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => onRedeployComponent(comp.componentId)}
                      loading={loading}
                    >
                      Redeploy {comp.type}
                    </Button>
                  )}
                  {onRollbackComponent && (
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => onRollbackComponent(comp.componentId)}
                      loading={loading}
                    >
                      <RotateCcw className="h-3 w-3" />
                      Rollback {comp.type}
                    </Button>
                  )}
                </React.Fragment>
              ))}
            </div>
          </div>
        </>
      )}
    </Card>
  );
}

FullstackErrorSummary.displayName = 'FullstackErrorSummary';
