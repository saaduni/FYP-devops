'use client';

import * as React from 'react';
import Link from 'next/link';
import { Card } from '@/components/ui/card';
import { Badge, type BadgeVariant } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { wsManager } from '@/lib/websocket';
import type { Deployment, DeploymentStatus } from '@/types';

export interface RecentDeploymentsProps {
  initialDeployments: Deployment[];
}

/**
 * Recent deployments component with real-time updates
 * Displays recent deployments with status badges and quick actions
 * Requirements: 3.2, 3.6
 */
export function RecentDeployments({ initialDeployments }: RecentDeploymentsProps) {
  const [deployments, setDeployments] = React.useState<Deployment[]>(initialDeployments);

  // Update deployments when initialDeployments changes (from server)
  React.useEffect(() => {
    setDeployments(initialDeployments);
  }, [initialDeployments]);

  // Subscribe to WebSocket updates for active deployments
  // Only reconnect when the set of active deployment IDs changes,
  // not on every status/progress update.
  const activeIdsKey = React.useMemo(() => {
    return deployments
      .filter((d) => d.status === 'pending' || d.status === 'applying')
      .map((d) => d.deploymentId)
      .sort()
      .join(',');
  }, [deployments]);

  React.useEffect(() => {
    const activeDeployments = deployments.filter(
      (d) => d.status === 'pending' || d.status === 'applying'
    );

    const connectionKeys: string[] = [];

    activeDeployments.forEach((deployment) => {
      // Get token from cookie (client-side)
      const token = document.cookie
        .split('; ')
        .find((row) => row.startsWith('auth_token='))
        ?.split('=')[1];

      if (!token) return;

      const key = wsManager.connectDeployment(deployment.deploymentId, token, {
        onStatus: (status, progress, currentStep) => {
          setDeployments((prev) =>
            prev.map((d) =>
              d.deploymentId === deployment.deploymentId
                ? { ...d, status, progress, currentStep }
                : d
            )
          );
        },
        onLog: () => {
          // Logs are handled in the deployment detail page
        },
      });

      connectionKeys.push(key);
    });

    return () => {
      connectionKeys.forEach((key) => wsManager.disconnect(key));
    };
  }, [activeIdsKey]);

  return (
    <Card padding="lg">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">
          Recent Deployments
        </h2>
        <Link
          href="/deployments"
          className="text-sm text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors"
        >
          View all →
        </Link>
      </div>

      {deployments.length === 0 ? (
        <EmptyState />
      ) : (
        <div className="space-y-3">
          {deployments.map((deployment) => {
            const depId = deployment.deploymentId || deployment.deployment_id || '';
            return (
              <DeploymentItem key={depId} deployment={deployment} />
            );
          })}
        </div>
      )}
    </Card>
  );
}

function DeploymentItem({ deployment }: { deployment: Deployment }) {
  const statusVariant = getStatusVariant(deployment.status);
  const isActive = deployment.status === 'pending' || deployment.status === 'applying' || deployment.status === 'deploying' || deployment.status === 'in_progress' || deployment.status === 'starting';
  const depId = deployment.deploymentId || deployment.deployment_id || '';
  const appName = deployment.appName || deployment.appId || deployment.app_id || '';

  return (
    <div className="flex items-center justify-between p-3 rounded-lg bg-[var(--background-tertiary)] hover:bg-[var(--background-hover)] transition-colors">
      <div className="flex items-center gap-3 min-w-0">
        <Badge variant={statusVariant} dot={isActive}>
          {formatStatus(deployment.status)}
        </Badge>
        <div className="min-w-0">
          <Link
            href={`/deployments/${depId}`}
            className="text-sm font-medium text-[var(--text-primary)] hover:underline truncate block"
          >
            {appName ? `${appName}` : `${depId.slice(0, 8)}...`}
          </Link>
          <p className="text-xs text-[var(--text-tertiary)] truncate">
            {deployment.currentStep || deployment.url || 'Initializing...'}
          </p>
        </div>
      </div>

      <div className="flex items-center gap-2">
        {isActive && deployment.progress !== undefined && (
          <div className="text-xs text-[var(--text-secondary)]">
            {deployment.progress}%
          </div>
        )}
        <DeploymentActions deployment={deployment} />
      </div>
    </div>
  );
}

function DeploymentActions({ deployment }: { deployment: Deployment }) {
  const depId = deployment.deploymentId || deployment.deployment_id || '';
  return (
    <div className="flex items-center gap-1">
      <Link href={`/deployments/${depId}/logs`}>
        <Button variant="ghost" size="sm" aria-label="View logs">
          <LogsIcon />
        </Button>
      </Link>
      {(deployment.status === 'succeeded' || deployment.status === 'completed') && (
        <Button
          variant="ghost"
          size="sm"
          aria-label="Rollback deployment"
          onClick={() => {
            window.location.href = `/deployments/${depId}?action=rollback`;
          }}
        >
          <RollbackIcon />
        </Button>
      )}
    </div>
  );
}

function EmptyState() {
  return (
    <div className="text-center py-8">
      <div className="mx-auto w-12 h-12 rounded-full bg-[var(--background-tertiary)] flex items-center justify-center mb-3">
        <DeployIcon />
      </div>
      <p className="text-sm text-[var(--text-secondary)]">No recent deployments</p>
      <p className="text-xs text-[var(--text-tertiary)] mt-1">
        Deploy your first application to get started
      </p>
    </div>
  );
}

function getStatusVariant(status: DeploymentStatus): BadgeVariant {
  switch (status) {
    case 'succeeded':
    case 'completed':
      return 'success';
    case 'failed':
      return 'error';
    case 'applying':
    case 'deploying':
    case 'in_progress':
    case 'starting':
      return 'info';
    case 'pending':
      return 'warning';
    case 'rolled_back':
      return 'neutral';
    case 'draft':
    default:
      return 'neutral';
  }
}

function formatStatus(status: DeploymentStatus): string {
  switch (status) {
    case 'succeeded':
      return 'Succeeded';
    case 'completed':
      return 'Completed';
    case 'failed':
      return 'Failed';
    case 'applying':
    case 'deploying':
    case 'in_progress':
    case 'starting':
      return 'Deploying';
    case 'pending':
      return 'Pending';
    case 'rolled_back':
      return 'Rolled Back';
    case 'draft':
      return 'Draft';
    default:
      return status;
  }
}

function LogsIcon() {
  return (
    <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m0 12.75h7.5m-7.5 3H12M10.5 2.25H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z" />
    </svg>
  );
}

function RollbackIcon() {
  return (
    <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M9 15L3 9m0 0l6-6M3 9h12a6 6 0 010 12h-3" />
    </svg>
  );
}

function DeployIcon() {
  return (
    <svg className="h-5 w-5 text-[var(--text-tertiary)]" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M3 8.25V18a2.25 2.25 0 002.25 2.25h13.5A2.25 2.25 0 0021 18V8.25m-18 0V6a2.25 2.25 0 012.25-2.25h13.5A2.25 2.25 0 0121 6v2.25m-18 0h18M5.25 6h.008v.008H5.25V6zM7.5 6h.008v.008H7.5V6zm2.25 0h.008v.008H9.75V6z" />
    </svg>
  );
}

RecentDeployments.displayName = 'RecentDeployments';
