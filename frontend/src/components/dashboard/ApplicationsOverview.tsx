'use client';

import * as React from 'react';
import Link from 'next/link';
import { Card } from '@/components/ui/card';
import { Badge, type BadgeVariant } from '@/components/ui/badge';
import type { Application, EnvironmentStatus } from '@/types';

export interface ApplicationsOverviewProps {
  applications: Application[];
}

/**
 * Applications overview grid component
 * Displays application cards with name, tech stack, environment status
 * Requirements: 3.3
 */
export function ApplicationsOverview({ applications }: ApplicationsOverviewProps) {
  return (
    <Card padding="lg">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">
          Applications
        </h2>
        <Link
          href="/applications"
          className="text-sm text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors"
        >
          View all →
        </Link>
      </div>

      {applications.length === 0 ? (
        <EmptyState />
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {applications.slice(0, 4).map((app) => (
            <ApplicationCard key={app.appId} application={app} />
          ))}
        </div>
      )}
    </Card>
  );
}

function ApplicationCard({ application }: { application: Application }) {
  const lastDeployment = getLastDeploymentTime(application);

  return (
    <Link href={`/applications/${application.appId}`}>
      <div className="p-4 rounded-lg bg-[var(--background-tertiary)] hover:bg-[var(--background-hover)] border border-transparent hover:border-[var(--border-hover)] transition-all cursor-pointer">
        <div className="flex items-start justify-between mb-2">
          <div className="min-w-0 flex-1">
            <h3 className="text-sm font-medium text-[var(--text-primary)] truncate">
              {application.name}
            </h3>
            <p className="text-xs text-[var(--text-tertiary)] mt-0.5">
              {application.techStack}
            </p>
          </div>
          <AppIcon sourceType={application.sourceType} />
        </div>

        {/* Environment Status Indicators */}
        <div className="flex items-center gap-1.5 mt-3">
          {application.environments.map((env) => (
            <EnvironmentIndicator
              key={env.envId}
              name={env.name}
              status={env.status}
            />
          ))}
        </div>

        {/* Last Deployment Time */}
        {lastDeployment && (
          <p className="text-xs text-[var(--text-tertiary)] mt-2">
            Last deployed {lastDeployment}
          </p>
        )}
      </div>
    </Link>
  );
}

function EnvironmentIndicator({
  name,
  status,
}: {
  name: string;
  status: EnvironmentStatus;
}) {
  const variant = getEnvironmentStatusVariant(status);
  const isActive = status === 'deploying' || status === 'pending_approval';

  return (
    <Badge variant={variant} dot={isActive} className="text-[10px] px-1.5 py-0">
      {name}
    </Badge>
  );
}

function EmptyState() {
  return (
    <div className="text-center py-8">
      <div className="mx-auto w-12 h-12 rounded-full bg-[var(--background-tertiary)] flex items-center justify-center mb-3">
        <AppEmptyIcon />
      </div>
      <p className="text-sm text-[var(--text-secondary)]">No applications yet</p>
      <Link
        href="/applications/new"
        className="text-xs text-[var(--accent-blue)] hover:underline mt-1 inline-block"
      >
        Create your first application →
      </Link>
    </div>
  );
}

function getEnvironmentStatusVariant(status: EnvironmentStatus): BadgeVariant {
  switch (status) {
    case 'active':
      return 'success';
    case 'deploying':
      return 'info';
    case 'failed':
      return 'error';
    case 'pending_approval':
      return 'warning';
    case 'stopped':
      return 'neutral';
    default:
      return 'neutral';
  }
}

function getLastDeploymentTime(application: Application): string | null {
  // Find the most recent deployment across all environments
  const lastDeploymentEnv = application.environments.find(
    (env) => env.lastDeploymentId
  );

  if (!lastDeploymentEnv) return null;

  // For now, return a relative time based on updatedAt
  const updatedAt = new Date(application.updatedAt);
  const now = new Date();
  const diffMs = now.getTime() - updatedAt.getTime();
  const diffMins = Math.floor(diffMs / 60000);
  const diffHours = Math.floor(diffMins / 60);
  const diffDays = Math.floor(diffHours / 24);

  if (diffMins < 1) return 'just now';
  if (diffMins < 60) return `${diffMins}m ago`;
  if (diffHours < 24) return `${diffHours}h ago`;
  if (diffDays < 7) return `${diffDays}d ago`;
  return updatedAt.toLocaleDateString();
}

function AppIcon({ sourceType }: { sourceType: 'github' | 'zip' }) {
  if (sourceType === 'github') {
    return (
      <svg
        className="h-4 w-4 text-[var(--text-tertiary)]"
        fill="currentColor"
        viewBox="0 0 24 24"
      >
        <path d="M12 0c-6.626 0-12 5.373-12 12 0 5.302 3.438 9.8 8.207 11.387.599.111.793-.261.793-.577v-2.234c-3.338.726-4.033-1.416-4.033-1.416-.546-1.387-1.333-1.756-1.333-1.756-1.089-.745.083-.729.083-.729 1.205.084 1.839 1.237 1.839 1.237 1.07 1.834 2.807 1.304 3.492.997.107-.775.418-1.305.762-1.604-2.665-.305-5.467-1.334-5.467-5.931 0-1.311.469-2.381 1.236-3.221-.124-.303-.535-1.524.117-3.176 0 0 1.008-.322 3.301 1.23.957-.266 1.983-.399 3.003-.404 1.02.005 2.047.138 3.006.404 2.291-1.552 3.297-1.23 3.297-1.23.653 1.653.242 2.874.118 3.176.77.84 1.235 1.911 1.235 3.221 0 4.609-2.807 5.624-5.479 5.921.43.372.823 1.102.823 2.222v3.293c0 .319.192.694.801.576 4.765-1.589 8.199-6.086 8.199-11.386 0-6.627-5.373-12-12-12z" />
      </svg>
    );
  }

  return (
    <svg
      className="h-4 w-4 text-[var(--text-tertiary)]"
      fill="none"
      viewBox="0 0 24 24"
      stroke="currentColor"
      strokeWidth={1.5}
    >
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        d="M20.25 7.5l-.625 10.632a2.25 2.25 0 01-2.247 2.118H6.622a2.25 2.25 0 01-2.247-2.118L3.75 7.5m8.25 3v6.75m0 0l-3-3m3 3l3-3M3.375 7.5h17.25c.621 0 1.125-.504 1.125-1.125v-1.5c0-.621-.504-1.125-1.125-1.125H3.375c-.621 0-1.125.504-1.125 1.125v1.5c0 .621.504 1.125 1.125 1.125z"
      />
    </svg>
  );
}

function AppEmptyIcon() {
  return (
    <svg
      className="h-5 w-5 text-[var(--text-tertiary)]"
      fill="none"
      viewBox="0 0 24 24"
      stroke="currentColor"
      strokeWidth={1.5}
    >
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        d="M6.429 9.75L2.25 12l4.179 2.25m0-4.5l5.571 3 5.571-3m-11.142 0L2.25 7.5 12 2.25l9.75 5.25-4.179 2.25m0 0L21.75 12l-4.179 2.25m0 0l4.179 2.25L12 21.75 2.25 16.5l4.179-2.25m11.142 0l-5.571 3-5.571-3"
      />
    </svg>
  );
}

ApplicationsOverview.displayName = 'ApplicationsOverview';
