'use client';

import * as React from 'react';
import Link from 'next/link';
import { Badge, type BadgeVariant } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import type { Deployment, Application, DeploymentStatus } from '@/types';
import { 
  ExternalLink, 
  FileText, 
  RotateCcw,
  Clock,
  MapPin,
  Globe
} from 'lucide-react';

export interface DeploymentCardProps {
  deployment: Deployment;
  application?: Application;
  onViewLogs?: () => void;
  onRollback?: () => void;
}

/**
 * Map deployment status to badge variant
 */
function getStatusVariant(status: DeploymentStatus): BadgeVariant {
  switch (status) {
    case 'succeeded':
    case 'completed':
      return 'success';
    case 'failed':
    case 'rollback_failed':
      return 'error';
    case 'applying':
    case 'pending':
    case 'deploying':
    case 'in_progress':
    case 'starting':
    case 'building':
    case 'rolling_back':
      return 'warning';
    case 'rolled_back':
      return 'info';
    case 'draft':
    default:
      return 'neutral';
  }
}

/**
 * Format deployment status for display
 */
function formatStatus(status: DeploymentStatus): string {
  switch (status) {
    case 'succeeded':
      return 'Succeeded';
    case 'completed':
      return 'Completed';
    case 'failed':
      return 'Failed';
    case 'applying':
      return 'Applying';
    case 'deploying':
      return 'Deploying';
    case 'in_progress':
      return 'In Progress';
    case 'starting':
      return 'Starting';
    case 'pending':
      return 'Pending';
    case 'rolled_back':
      return 'Rolled Back';
    case 'building':
      return 'Building';
    case 'rolling_back':
      return 'Rolling Back';
    case 'rollback_failed':
      return 'Rollback Failed';
    case 'draft':
      return 'Draft';
    default:
      return status;
  }
}

/**
 * Calculate deployment duration
 */
function calculateDuration(startTime: string, endTime?: string): string {
  const start = new Date(startTime);
  const end = endTime ? new Date(endTime) : new Date();
  const diffMs = end.getTime() - start.getTime();
  
  const seconds = Math.floor(diffMs / 1000);
  const minutes = Math.floor(seconds / 60);
  const hours = Math.floor(minutes / 60);
  
  if (hours > 0) {
    return `${hours}h ${minutes % 60}m`;
  }
  if (minutes > 0) {
    return `${minutes}m ${seconds % 60}s`;
  }
  return `${seconds}s`;
}

/**
 * Format timestamp for display
 */
function formatTimestamp(timestamp: string): string {
  const date = new Date(timestamp);
  return date.toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

/**
 * Deployment card component for table row display
 * Shows deployment ID, app, env, status, duration with animated badge for running deployments
 * 
 * Accessibility features:
 * - Proper ARIA labels for all interactive elements
 * - Status announced to screen readers
 * - Icons hidden from screen readers
 * Requirements: 7.2, 13.4, 13.6
 */
export function DeploymentCard({
  deployment,
  application,
  onViewLogs,
  onRollback,
}: DeploymentCardProps) {
  const isRunning = deployment.status === 'applying' || deployment.status === 'pending' || deployment.status === 'deploying' || deployment.status === 'in_progress' || deployment.status === 'starting';
  const canRollback = deployment.status === 'succeeded' || deployment.status === 'completed';
  
  // Handle both camelCase and snake_case field names from backend
  const depId = deployment.deploymentId || deployment.deployment_id || '';
  const appId = deployment.appId || deployment.app_id || '';
  const startTime = deployment.startTime || deployment.created_at || '';
  const region = deployment.awsRegion || 'us-east-1';
  
  // Find environment name
  const environment = application?.environments?.find(env => env.envId === deployment.envId);
  const envName = environment?.name || deployment.envId || '-';
  const appName = deployment.appName || application?.name || appId.slice(0, 12) || 'Unknown';

  return (
    <div 
      className="grid grid-cols-[1fr_1fr_120px_120px_100px_100px] gap-4 px-4 py-3 bg-[var(--background-secondary)] hover:bg-[var(--background-hover)] transition-colors items-center"
      role="row"
      aria-label={`Deployment ${deployment.deploymentId.slice(0, 8)} for ${appName}, status: ${formatStatus(deployment.status)}`}
    >
      {/* Deployment Info */}
      <div className="min-w-0" role="cell">
        <Link 
          href={`/deployments/${depId}`}
          className="text-sm font-medium text-[var(--text-primary)] hover:text-[var(--accent-blue)] truncate block"
          aria-label={`View deployment ${depId.slice(0, 8)}`}
        >
          {depId.slice(0, 8)}...
        </Link>
        <p className="text-xs text-[var(--text-tertiary)] mt-0.5">
          {startTime ? formatTimestamp(startTime) : '-'}
        </p>
      </div>

      {/* Application / Environment */}
      <div className="min-w-0" role="cell">
        <p className="text-sm text-[var(--text-primary)] truncate">
          {appName}
        </p>
        <div className="flex items-center gap-2 mt-0.5">
          <p className="text-xs text-[var(--text-tertiary)] truncate">
            {envName}
          </p>
          {deployment.url && (
            <a
              href={deployment.url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-xs text-emerald-400 hover:underline flex items-center gap-0.5"
              onClick={(e) => e.stopPropagation()}
            >
              <Globe className="h-3 w-3" />
              URL
            </a>
          )}
        </div>
      </div>

      {/* Status */}
      <div role="cell">
        <Badge 
          variant={getStatusVariant(deployment.status)} 
          dot={isRunning}
          announceStatus={true}
        >
          {formatStatus(deployment.status)}
        </Badge>
        {isRunning && deployment.progress !== undefined && deployment.progress > 0 && (
          <p className="text-xs text-[var(--text-tertiary)] mt-1" aria-label={`Progress: ${deployment.progress}%`}>
            {deployment.progress}%
          </p>
        )}
      </div>

      {/* Duration */}
      <div className="flex items-center gap-1.5 text-sm text-[var(--text-secondary)]" role="cell">
        <Clock className="h-3.5 w-3.5" aria-hidden="true" />
        <span aria-label={`Duration: ${startTime ? calculateDuration(startTime, deployment.endTime) : '-'}`}>
          {startTime ? calculateDuration(startTime, deployment.endTime) : '-'}
        </span>
      </div>

      {/* Region */}
      <div className="flex items-center gap-1.5 text-sm text-[var(--text-secondary)]" role="cell">
        <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
        <span className="truncate" aria-label={`Region: ${region}`}>
          {region}
        </span>
      </div>

      {/* Actions */}
      <div className="flex items-center gap-1" role="cell">
        <Link href={`/deployments/${depId}/logs`}>
          <Button variant="ghost" size="sm" aria-label={`View logs for deployment ${depId.slice(0, 8)}`}>
            <FileText className="h-4 w-4" aria-hidden="true" />
          </Button>
        </Link>
        {canRollback && (
          <Button 
            variant="ghost" 
            size="sm" 
            onClick={onRollback}
            aria-label={`Rollback deployment ${depId.slice(0, 8)}`}
          >
            <RotateCcw className="h-4 w-4" aria-hidden="true" />
          </Button>
        )}
        <Link href={`/deployments/${depId}`}>
          <Button variant="ghost" size="sm" aria-label={`View details for deployment ${depId.slice(0, 8)}`}>
            <ExternalLink className="h-4 w-4" aria-hidden="true" />
          </Button>
        </Link>
      </div>
    </div>
  );
}

/**
 * Standalone deployment card for grid/list views
 * 
 * Accessibility features:
 * - Card is a link with proper aria-label
 * - Progress bar has proper ARIA attributes
 * Requirements: 13.4
 */
export function DeploymentCardStandalone({
  deployment,
  application,
}: DeploymentCardProps) {
  const isRunning = deployment.status === 'applying' || deployment.status === 'pending';
  const environment = application?.environments.find(env => env.envId === deployment.envId);
  const envName = environment?.name || deployment.envId;
  const appName = application?.name || deployment.appId;

  return (
    <Link 
      href={`/deployments/${deployment.deploymentId}`}
      aria-label={`Deployment ${deployment.deploymentId.slice(0, 8)} for ${appName} in ${envName}, status: ${formatStatus(deployment.status)}`}
    >
      <div className="p-4 rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] hover:border-[var(--border-hover)] transition-all">
        <div className="flex items-start justify-between mb-3">
          <div>
            <p className="text-sm font-medium text-[var(--text-primary)]">
              {deployment.deploymentId.slice(0, 8)}...
            </p>
            <p className="text-xs text-[var(--text-tertiary)] mt-0.5">
              {formatTimestamp(deployment.startTime)}
            </p>
          </div>
          <Badge 
            variant={getStatusVariant(deployment.status)} 
            dot={isRunning}
            announceStatus={true}
          >
            {formatStatus(deployment.status)}
          </Badge>
        </div>

        <dl className="space-y-2">
          <div className="flex items-center justify-between text-sm">
            <dt className="text-[var(--text-secondary)]">Application</dt>
            <dd className="text-[var(--text-primary)]">{appName}</dd>
          </div>
          <div className="flex items-center justify-between text-sm">
            <dt className="text-[var(--text-secondary)]">Environment</dt>
            <dd className="text-[var(--text-primary)]">{envName}</dd>
          </div>
          <div className="flex items-center justify-between text-sm">
            <dt className="text-[var(--text-secondary)]">Duration</dt>
            <dd className="text-[var(--text-primary)]">
              {calculateDuration(deployment.startTime, deployment.endTime)}
            </dd>
          </div>
          <div className="flex items-center justify-between text-sm">
            <dt className="text-[var(--text-secondary)]">Region</dt>
            <dd className="text-[var(--text-primary)]">{deployment.awsRegion}</dd>
          </div>
        </dl>

        {isRunning && deployment.progress !== undefined && deployment.progress > 0 && (
          <div className="mt-3">
            <div className="flex items-center justify-between text-xs text-[var(--text-secondary)] mb-1">
              <span>Progress</span>
              <span>{deployment.progress}%</span>
            </div>
            <div 
              className="h-1.5 bg-[var(--background-tertiary)] rounded-full overflow-hidden"
              role="progressbar"
              aria-valuenow={deployment.progress}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label={`Deployment progress: ${deployment.progress}%`}
            >
              <div 
                className="h-full bg-[var(--status-info)] transition-all duration-300"
                style={{ width: `${deployment.progress}%` }}
              />
            </div>
          </div>
        )}
      </div>
    </Link>
  );
}

DeploymentCard.displayName = 'DeploymentCard';
DeploymentCardStandalone.displayName = 'DeploymentCardStandalone';
