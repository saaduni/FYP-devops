'use client';

import * as React from 'react';
import Link from 'next/link';
import { Card } from '@/components/ui/card';
import { Badge, type BadgeVariant } from '@/components/ui/badge';
import type { Application, Deployment, DeploymentStatus } from '@/types';
import { Github, FileArchive, ExternalLink, Clock, User, CheckCircle, XCircle, Loader2 } from 'lucide-react';

interface ApplicationOverviewTabProps {
  application: Application;
  recentDeployments: Deployment[];
}

/**
 * Overview tab for application detail page
 * Shows source info, quick stats, and recent deployments
 * Requirements: 4.6
 */
export function ApplicationOverviewTab({
  application,
  recentDeployments,
}: ApplicationOverviewTabProps) {
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      {/* Source Information */}
      <Card padding="lg">
        <h3 className="text-sm font-medium text-[var(--text-secondary)] mb-4">
          Source
        </h3>
        <div className="flex items-start gap-4">
          <div className="w-10 h-10 rounded-lg bg-[var(--background-tertiary)] flex items-center justify-center flex-shrink-0">
            {application.sourceType === 'github' ? (
              <Github className="h-5 w-5 text-[var(--text-secondary)]" />
            ) : (
              <FileArchive className="h-5 w-5 text-[var(--text-secondary)]" />
            )}
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium text-[var(--text-primary)]">
              {application.sourceType === 'github' ? 'GitHub Repository' : 'ZIP Upload'}
            </p>
            {application.sourceType === 'github' && application.sourceRepo && (
              <>
                <a
                  href={`https://github.com/${application.sourceRepo.owner}/${application.sourceRepo.repo}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-sm text-[var(--accent-blue)] hover:underline flex items-center gap-1 mt-1"
                >
                  {application.sourceRepo.owner}/{application.sourceRepo.repo}
                  <ExternalLink className="h-3 w-3" />
                </a>
                <p className="text-xs text-[var(--text-tertiary)] mt-1">
                  Branch: {application.sourceRepo.branch}
                </p>
              </>
            )}
          </div>
        </div>
      </Card>

      {/* Quick Stats */}
      <Card padding="lg">
        <h3 className="text-sm font-medium text-[var(--text-secondary)] mb-4">
          Quick Stats
        </h3>
        <div className="grid grid-cols-2 gap-4">
          <StatItem
            label="Environments"
            value={application.environments.length.toString()}
          />
          <StatItem
            label="Active"
            value={application.environments.filter((e) => e.status === 'active').length.toString()}
          />
          <StatItem
            label="Total Deployments"
            value={recentDeployments.length > 0 ? `${recentDeployments.length}+` : '0'}
          />
          <StatItem
            label="Tech Stack"
            value={application.techStack}
          />
        </div>
      </Card>

      {/* Recent Deployments */}
      <Card padding="lg" className="lg:col-span-2">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-medium text-[var(--text-secondary)]">
            Recent Deployments
          </h3>
          <Link
            href={`/deployments?appId=${application.appId}`}
            className="text-xs text-[var(--accent-blue)] hover:underline"
          >
            View all →
          </Link>
        </div>

        {recentDeployments.length === 0 ? (
          <div className="text-center py-8">
            <p className="text-sm text-[var(--text-tertiary)]">
              No deployments yet
            </p>
            <Link
              href={`/chat?appId=${application.appId}`}
              className="text-xs text-[var(--accent-blue)] hover:underline mt-1 inline-block"
            >
              Start your first deployment →
            </Link>
          </div>
        ) : (
          <div className="space-y-3">
            {recentDeployments.map((deployment) => (
              <DeploymentRow key={deployment.deploymentId} deployment={deployment} />
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}

function StatItem({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-xs text-[var(--text-tertiary)]">{label}</p>
      <p className="text-lg font-semibold text-[var(--text-primary)]">{value}</p>
    </div>
  );
}

function DeploymentRow({ deployment }: { deployment: Deployment }) {
  const statusVariant = getDeploymentStatusVariant(deployment.status);

  return (
    <Link href={`/deployments/${deployment.deploymentId}`}>
      <div className="flex items-center justify-between p-3 rounded-lg bg-[var(--background-tertiary)] hover:bg-[var(--background-hover)] transition-colors">
        <div className="flex items-center gap-3">
          <DeploymentStatusIcon status={deployment.status} className="h-4 w-4" />
          <div>
            <p className="text-sm font-medium text-[var(--text-primary)]">
              {deployment.currentStep || 'Deployment'}
            </p>
            <div className="flex items-center gap-2 text-xs text-[var(--text-tertiary)]">
              <span>{deployment.envId}</span>
              <span>•</span>
              <span>{deployment.awsRegion}</span>
            </div>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <Badge variant={statusVariant} dot={deployment.status === 'applying'}>
            {deployment.status}
          </Badge>
          <span className="text-xs text-[var(--text-tertiary)]">
            {getRelativeTime(deployment.startTime)}
          </span>
        </div>
      </div>
    </Link>
  );
}

function getDeploymentStatusVariant(status: DeploymentStatus): BadgeVariant {
  switch (status) {
    case 'succeeded':
      return 'success';
    case 'applying':
    case 'pending':
      return 'info';
    case 'failed':
      return 'error';
    case 'rolled_back':
      return 'warning';
    default:
      return 'neutral';
  }
}

function DeploymentStatusIcon({ status, className }: { status: DeploymentStatus; className?: string }) {
  const colorClass = getStatusIconColor(status);
  const combinedClassName = `${className || ''} ${colorClass}`.trim();
  
  switch (status) {
    case 'succeeded':
      return <CheckCircle className={combinedClassName} />;
    case 'applying':
    case 'pending':
      return <Loader2 className={combinedClassName} />;
    case 'failed':
      return <XCircle className={combinedClassName} />;
    default:
      return <Clock className={combinedClassName} />;
  }
}

function getStatusIconColor(status: DeploymentStatus): string {
  switch (status) {
    case 'succeeded':
      return 'text-[var(--status-success)]';
    case 'applying':
    case 'pending':
      return 'text-[var(--status-info)] animate-spin';
    case 'failed':
      return 'text-[var(--status-error)]';
    default:
      return 'text-[var(--text-tertiary)]';
  }
}

function getRelativeTime(dateString: string): string {
  const date = new Date(dateString);
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffMins = Math.floor(diffMs / 60000);
  const diffHours = Math.floor(diffMins / 60);
  const diffDays = Math.floor(diffHours / 24);

  if (diffMins < 1) return 'just now';
  if (diffMins < 60) return `${diffMins}m ago`;
  if (diffHours < 24) return `${diffHours}h ago`;
  if (diffDays < 7) return `${diffDays}d ago`;
  return date.toLocaleDateString();
}

ApplicationOverviewTab.displayName = 'ApplicationOverviewTab';
