'use client';

import { Badge } from '@/components/ui/badge';
import type { ComponentStatus } from '@/types/deployment';

type DeploymentStatusLike = ComponentStatus | 'pending' | 'pending_approval' | 'starting' | 'in_progress' | 'deploying' | 'building' | 'succeeded' | 'completed' | 'failed' | 'rolled_back' | 'rolling_back' | 'rollback_failed' | 'partial' | 'not_deployed';

interface DeploymentStatusPillProps {
  status: DeploymentStatusLike;
  size?: 'sm' | 'md';
  animate?: boolean;
}

const STATUS_MAP: Record<string, { variant: 'success' | 'warning' | 'error' | 'info' | 'neutral'; label: string }> = {
  // Standard deployment statuses
  pending: { variant: 'neutral', label: 'Pending' },
  pending_approval: { variant: 'warning', label: 'Awaiting Approval' },
  draft: { variant: 'neutral', label: 'Draft' },
  starting: { variant: 'info', label: 'Starting' },
  in_progress: { variant: 'info', label: 'In Progress' },
  applying: { variant: 'info', label: 'Applying' },
  deploying: { variant: 'info', label: 'Deploying' },
  building: { variant: 'info', label: 'Building' },
  succeeded: { variant: 'success', label: 'Succeeded' },
  completed: { variant: 'success', label: 'Completed' },
  failed: { variant: 'error', label: 'Failed' },
  rolled_back: { variant: 'neutral', label: 'Rolled Back' },
  rolling_back: { variant: 'warning', label: 'Rolling Back' },
  rollback_failed: { variant: 'error', label: 'Rollback Failed' },
  partial: { variant: 'warning', label: 'Partial' },
  not_deployed: { variant: 'neutral', label: 'Not Deployed' },
  running: { variant: 'info', label: 'Running' },
};

export function DeploymentStatusPill({
  status,
  size = 'md',
  animate = false,
}: DeploymentStatusPillProps) {
  const config = STATUS_MAP[status] || STATUS_MAP.pending;

  return (
    <Badge
      variant={config.variant}
      dot={animate && (status === 'running' || status === 'deploying' || status === 'building' || status === 'in_progress' || status === 'rolling_back' || status === 'pending_approval')}
      announceStatus={status === 'failed' || status === 'succeeded' || status === 'completed'}
      className={size === 'sm' ? 'text-[10px] px-1.5 py-0' : ''}
    >
      {config.label}
    </Badge>
  );
}

DeploymentStatusPill.displayName = 'DeploymentStatusPill';
