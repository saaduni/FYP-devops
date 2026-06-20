'use client';

import * as React from 'react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import {
  Globe,
  Server,
  RotateCcw,
  Play,
  FileText,
  ExternalLink,
  Rocket,
  AlertCircle,
  CheckCircle2,
  Clock,
  Loader2,
} from 'lucide-react';
import type { ComponentInfo, ComponentStatus, ComponentType } from '@/types/deployment';

interface ComponentRowsProps {
  components: ComponentInfo[];
  deploymentId?: string;
  onRedeployComponent?: (componentId: string) => void;
  onViewLogs?: (componentId: string) => void;
  onDeployAll?: () => void;
  onRollbackAll?: () => void;
  loading?: boolean;
}

const STATUS_CONFIG: Record<ComponentStatus, { label: string; variant: 'success' | 'warning' | 'error' | 'info' | 'neutral'; icon: React.ReactNode }> = {
  pending: { label: 'Pending', variant: 'neutral', icon: <Clock className="h-3 w-3" /> },
  running: { label: 'Running', variant: 'info', icon: <Loader2 className="h-3 w-3 animate-spin" /> },
  succeeded: { label: 'Succeeded', variant: 'success', icon: <CheckCircle2 className="h-3 w-3" /> },
  failed: { label: 'Failed', variant: 'error', icon: <AlertCircle className="h-3 w-3" /> },
  partial: { label: 'Partial', variant: 'warning', icon: <AlertCircle className="h-3 w-3" /> },
  rolled_back: { label: 'Rolled Back', variant: 'neutral', icon: <RotateCcw className="h-3 w-3" /> },
  not_deployed: { label: 'Not Deployed', variant: 'neutral', icon: <Clock className="h-3 w-3" /> },
};

const TYPE_ICON: Record<ComponentType, React.ReactNode> = {
  frontend: <Globe className="h-4 w-4 text-blue-500" />,
  backend: <Server className="h-4 w-4 text-green-500" />,
  fullstack: <Rocket className="h-4 w-4 text-purple-500" />,
  mobile: <Globe className="h-4 w-4 text-orange-500" />,
  unknown: <Rocket className="h-4 w-4 text-gray-500" />,
};

export function ComponentRows({
  components,
  deploymentId,
  onRedeployComponent,
  onViewLogs,
  onDeployAll,
  onRollbackAll,
  loading = false,
}: ComponentRowsProps) {
  const hasAnyDeployed = components.some(c => c.status && c.status !== 'not_deployed');
  const hasAnyFailed = components.some(c => c.status === 'failed' || c.status === 'partial');

  return (
    <div className="space-y-4">
      {/* Shared full-stack actions */}
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-medium text-muted-foreground">Components</h3>
        <div className="flex gap-2">
          {onDeployAll && (
            <Button variant="primary" size="sm" onClick={onDeployAll} disabled={loading}>
              <Rocket className="mr-1 h-3 w-3" />
              Deploy All
            </Button>
          )}
          {hasAnyDeployed && onRollbackAll && (
            <Button variant="secondary" size="sm" onClick={onRollbackAll} disabled={loading}>
              <RotateCcw className="mr-1 h-3 w-3" />
              Rollback All
            </Button>
          )}
        </div>
      </div>

      {/* Component list */}
      <div className="space-y-2">
        {components.map(comp => {
          const statusCfg = STATUS_CONFIG[comp.status || 'not_deployed'];
          const typeIcon = TYPE_ICON[comp.type] || TYPE_ICON.unknown;

          return (
            <div
              key={comp.id}
              className="flex items-center gap-4 rounded-lg border p-4 hover:bg-muted/50 transition-colors"
            >
              {/* Icon + Name */}
              <div className="flex items-center gap-3 min-w-[180px]">
                {typeIcon}
                <div>
                  <div className="font-medium text-sm">{comp.path}</div>
                  <div className="text-xs text-muted-foreground">{comp.framework}</div>
                </div>
              </div>

              {/* Type */}
              <div className="w-[80px]">
                <span className="capitalize text-sm">{comp.type}</span>
              </div>

              {/* Status */}
              <div className="w-[120px]">
                <Badge variant={statusCfg.variant} dot={comp.status === 'running'}>
                  {statusCfg.label}
                </Badge>
              </div>

              {/* URL */}
              <div className="flex-1 min-w-0">
                {comp.url ? (
                  <a
                    href={comp.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex items-center gap-1 text-sm text-blue-600 hover:underline dark:text-blue-400 truncate"
                  >
                    {comp.url.replace(/^https?:\/\//, '')}
                    <ExternalLink className="h-3 w-3 shrink-0" />
                  </a>
                ) : (
                  <span className="text-sm text-muted-foreground">—</span>
                )}
              </div>

              {/* Last Deploy */}
              <div className="w-[100px]">
                <span className="text-sm text-muted-foreground">
                  {comp.lastDeployedAt
                    ? new Date(comp.lastDeployedAt).toLocaleDateString()
                    : '—'}
                </span>
              </div>

              {/* Actions */}
              <div className="flex items-center gap-1">
                {onViewLogs && (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => onViewLogs(comp.id)}
                    aria-label={`View logs for ${comp.path}`}
                  >
                    <FileText className="h-4 w-4" />
                  </Button>
                )}
                {onRedeployComponent && comp.status !== 'running' && (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => onRedeployComponent(comp.id)}
                    aria-label={`Redeploy ${comp.path}`}
                  >
                    <Play className="h-4 w-4" />
                  </Button>
                )}
                {comp.url && (
                  <Button
                    variant="ghost"
                    size="sm"
                    asChild
                    aria-label={`Open ${comp.path} URL`}
                  >
                    <a href={comp.url} target="_blank" rel="noopener noreferrer">
                      <ExternalLink className="h-4 w-4" />
                    </a>
                  </Button>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* Error summary for partial failures */}
      {hasAnyFailed && (
        <div className="rounded-lg border border-yellow-200 bg-yellow-50 p-3 dark:border-yellow-800 dark:bg-yellow-950">
          <div className="flex items-start gap-2">
            <AlertCircle className="h-4 w-4 text-yellow-600 mt-0.5 shrink-0" />
            <div className="text-sm text-yellow-800 dark:text-yellow-200">
              <span className="font-medium">Partial deployment:</span>{' '}
              {components
                .filter(c => c.status === 'failed')
                .map(c => c.path)
                .join(', ')}{' '}
              failed. Other components are still running. You can redeploy failed components individually.
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
