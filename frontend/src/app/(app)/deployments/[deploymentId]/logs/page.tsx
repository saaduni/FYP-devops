import { Suspense } from 'react';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import {
  getDeploymentCanonical,
  getDeploymentLogsCanonical,
} from '@/lib/data/deployments';
import { getApplication } from '@/lib/data/applications';
import { LogViewer } from '@/components/deployments/LogViewer';
import { RouteAutoRefresh } from '@/components/shared/RouteAutoRefresh';
import {
  isActiveStatus,
  statusBadgeStyle,
  statusLabel,
} from '@/types';
import { ArrowLeft, ExternalLink } from 'lucide-react';

interface DeploymentLogsPageProps {
  params: Promise<{ deploymentId: string }>;
}

/**
 * Deployment Logs Page — full-screen log viewer.
 *
 * Streams via WebSocket with an automatic REST-polling fallback inside
 * {@link LogViewer}. Initial logs are fetched through the canonical
 * endpoint so the user sees history immediately on page load (critical
 * for resume-from-mid-deploy UX).
 */
export default async function DeploymentLogsPage({ params }: DeploymentLogsPageProps) {
  const { deploymentId } = await params;

  // Fetch deployment (canonical envelope) + initial canonical logs in
  // parallel — the logs endpoint is tag-cached with a 3s TTL so this is
  // effectively free.
  let deployment;
  let initialLogsResponse;
  try {
    [deployment, initialLogsResponse] = await Promise.all([
      getDeploymentCanonical(deploymentId),
      getDeploymentLogsCanonical(deploymentId).catch(() => ({
        deploymentId,
        componentId: null,
        stage: null,
        logs: [],
        count: 0,
        nextToken: null,
      })),
    ]);
  } catch (error) {
    notFound();
  }

  // Fetch application data for context
  const application = await getApplication(deployment.appId).catch(() => null);
  const environment = application?.environments.find(env => env.envId === deployment.envId);

  const canonical = deployment.canonicalStatus;
  const badge = statusBadgeStyle(canonical);
  const isRunning = isActiveStatus(canonical);

  return (
    <div className="flex flex-col h-screen bg-[var(--background-primary)]">
      <RouteAutoRefresh enabled={isRunning} intervalMs={5000} />
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--border-default)] bg-[var(--background-secondary)]">
        <div className="flex items-center gap-4">
          <Link href={`/deployments/${deploymentId}`}>
            <Button variant="ghost" size="sm">
              <ArrowLeft className="h-4 w-4" />
              Back to Deployment
            </Button>
          </Link>
          
          <div className="h-6 w-px bg-[var(--border-default)]" />
          
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-lg font-semibold text-[var(--text-primary)]">
                Deployment Logs
              </h1>
              <Badge variant={badge.variant} dot={badge.live}>
                {statusLabel(canonical)}
              </Badge>
            </div>
            <p className="text-sm text-[var(--text-secondary)]">
              {application?.name || deployment.appId} / {environment?.name || deployment.envId}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Link href={`/deployments/${deploymentId}`}>
            <Button variant="secondary" size="sm">
              <ExternalLink className="h-4 w-4" />
              View Details
            </Button>
          </Link>
        </div>
      </div>

      {/* Log Viewer - Full Height */}
      <div className="flex-1 p-4 overflow-hidden">
        <Suspense fallback={<LogViewerSkeleton />}>
          <LogViewer
            deploymentId={deploymentId}
            initialLogs={initialLogsResponse.logs}
            streaming={isRunning}
          />
        </Suspense>
      </div>
    </div>
  );
}

function LogViewerSkeleton() {
  return (
    <div className="h-full rounded-lg border border-[var(--border-default)] bg-[var(--background-primary)] overflow-hidden">
      {/* Toolbar Skeleton */}
      <div className="flex items-center gap-3 p-3 border-b border-[var(--border-default)] bg-[var(--background-secondary)]">
        <div className="h-9 w-48 bg-[var(--background-tertiary)] rounded animate-pulse" />
        <div className="h-9 w-32 bg-[var(--background-tertiary)] rounded animate-pulse" />
        <div className="h-9 w-24 bg-[var(--background-tertiary)] rounded animate-pulse" />
        <div className="h-9 w-24 bg-[var(--background-tertiary)] rounded animate-pulse" />
      </div>
      {/* Content Skeleton */}
      <div className="p-4 space-y-2">
        {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((i) => (
          <div 
            key={i} 
            className="h-5 bg-[var(--background-tertiary)] rounded animate-pulse"
            style={{ width: `${Math.random() * 40 + 60}%` }}
          />
        ))}
      </div>
    </div>
  );
}
