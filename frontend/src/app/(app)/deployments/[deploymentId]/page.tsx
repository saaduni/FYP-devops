import Link from 'next/link';
import { notFound } from 'next/navigation';
import { PageContainer } from '@/components/layout/PageContainer';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Card } from '@/components/ui/card';
import { getDeploymentCanonical } from '@/lib/data/deployments';
import { getApplication } from '@/lib/data/applications';
import { DeploymentTimeline } from '@/components/deployments/DeploymentTimeline';
import { DeploymentActions } from '@/components/deployments/DeploymentActions';
import { DeploymentErrorSummary } from '@/components/deployments/DeploymentErrorSummary';
import { RouteAutoRefresh } from '@/components/shared/RouteAutoRefresh';
import {
  isActiveStatus,
  normalizeStatus,
  statusBadgeStyle,
  statusLabel,
} from '@/types';
import { 
  ArrowLeft, 
  FileText, 
  Clock, 
  MapPin, 
  User,
  Calendar,
  GitBranch
} from 'lucide-react';

interface DeploymentDetailPageProps {
  params: Promise<{ deploymentId: string }>;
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
    return `${hours}h ${minutes % 60}m ${seconds % 60}s`;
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
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

/**
 * Deployment Detail Page - Server Component
 * Displays deployment info, status, and progress stepper for running deployments
 * Requirements: 7.3
 */
export default async function DeploymentDetailPage({ params }: DeploymentDetailPageProps) {
  const { deploymentId } = await params;

  // Fetch deployment data (canonical envelope: status + timeline +
  // monitoringTarget merged in by the B1 assembler).
  let deployment;
  try {
    deployment = await getDeploymentCanonical(deploymentId);
  } catch (error) {
    notFound();
  }

  // Fetch application data
  const application = await getApplication(deployment.appId).catch(() => null);

  // Route all status logic through the canonical vocabulary so this page
  // and the logs page always agree with the app card's rollup.
  const canonical = deployment.canonicalStatus;
  const badge = statusBadgeStyle(canonical);
  const isRunning = isActiveStatus(canonical);
  const isFailed = canonical === 'failed';
  const canRollback = canonical === 'succeeded';

  return (
    <PageContainer>
      <RouteAutoRefresh enabled={isRunning} intervalMs={5000} />
      <div className="space-y-6">
        {/* Header */}
        <div className="flex items-start justify-between">
          <div className="space-y-1">
            <div className="flex items-center gap-3">
              <Link href="/deployments">
                <Button variant="ghost" size="sm">
                  <ArrowLeft className="h-4 w-4" />
                  Back
                </Button>
              </Link>
              <h1 className="text-2xl font-semibold text-foreground">
                Deployment Details
              </h1>
              <Badge variant={badge.variant} dot={badge.live}>
                {statusLabel(canonical)}
              </Badge>
            </div>
            <p className="text-foreground-secondary">
              {deployment.deploymentId}
            </p>
          </div>
          
          <div className="flex items-center gap-2">
            <Link href={`/deployments/${deploymentId}/logs`}>
              <Button variant="secondary">
                <FileText className="h-4 w-4" />
                View Logs
              </Button>
            </Link>
            <DeploymentActions 
              deployment={deployment} 
              canRollback={canRollback}
            />
          </div>
        </div>

        {/* Progress Stepper for Running Deployments */}
        {isRunning && (
          <Card padding="lg">
            <h2 className="text-lg font-medium text-[var(--text-primary)] mb-4">
              Deployment Progress
            </h2>
            <DeploymentTimeline 
              status={deployment.status}
              currentStep={deployment.currentStep}
              progress={deployment.progress}
            />
          </Card>
        )}

        {/* Error Summary for Failed Deployments */}
        {isFailed && deployment.errorDetails && (
          <DeploymentErrorSummary 
            errorDetails={deployment.errorDetails}
            deploymentId={deploymentId}
          />
        )}

        {/* Deployment Info Grid */}
        <div className="grid gap-6 md:grid-cols-2">
          {/* Basic Info */}
          <Card padding="lg">
            <h2 className="text-lg font-medium text-[var(--text-primary)] mb-4">
              Deployment Information
            </h2>
            <div className="space-y-4">
              <InfoRow 
                icon={<GitBranch className="h-4 w-4" />}
                label="Application"
                value={application?.name || deployment.appName || deployment.appId}
              />
              {deployment.url && (
                <InfoRow 
                  icon={<MapPin className="h-4 w-4" />}
                  label="Deployed URL"
                  value={
                    <a 
                      href={deployment.url} 
                      target="_blank" 
                      rel="noopener noreferrer"
                      className="text-[var(--accent-blue)] hover:underline break-all"
                    >
                      {deployment.url}
                    </a>
                  }
                />
              )}
              <InfoRow 
                icon={<MapPin className="h-4 w-4" />}
                label="Type"
                value={deployment.deployment_type || 'N/A'}
              />
              <InfoRow 
                icon={<MapPin className="h-4 w-4" />}
                label="Region"
                value={deployment.awsRegion || 'us-east-1'}
              />
              <InfoRow 
                icon={<User className="h-4 w-4" />}
                label="Trigger"
                value={deployment.trigger === 'webhook' 
                  ? `Webhook push by ${deployment.pusher || 'unknown'}`
                  : deployment.trigger === 'auto_rollback'
                    ? 'Automatic rollback'
                    : 'Manual deployment'
                }
              />
              {deployment.version && (
                <InfoRow 
                  icon={<GitBranch className="h-4 w-4" />}
                  label="Version"
                  value={`v${deployment.version}`}
                />
              )}
              {(deployment.commitSha || deployment.commit_sha) && (
                <InfoRow 
                  icon={<GitBranch className="h-4 w-4" />}
                  label="Commit"
                  value={`${(deployment.commitSha || deployment.commit_sha || '').slice(0, 8)} — ${deployment.commitMessage || deployment.commit_message || ''}`}
                />
              )}
              {deployment.branch && (
                <InfoRow 
                  icon={<GitBranch className="h-4 w-4" />}
                  label="Branch"
                  value={deployment.branch}
                />
              )}
              {deployment.rollbackOfDeploymentId && (
                <InfoRow 
                  icon={<GitBranch className="h-4 w-4" />}
                  label="Rollback Of"
                  value={
                    <Link 
                      href={`/deployments/${deployment.rollbackOfDeploymentId}`}
                      className="text-[var(--accent-blue)] hover:underline"
                    >
                      {deployment.rollbackOfDeploymentId.slice(0, 8)}...
                    </Link>
                  }
                />
              )}
              {deployment.rollbackReason && (
                <InfoRow 
                  icon={<GitBranch className="h-4 w-4" />}
                  label="Rollback Reason"
                  value={deployment.rollbackReason}
                />
              )}
            </div>
          </Card>

          {/* Timing Info */}
          <Card padding="lg">
            <h2 className="text-lg font-medium text-[var(--text-primary)] mb-4">
              Timing
            </h2>
            <div className="space-y-4">
              <InfoRow 
                icon={<Calendar className="h-4 w-4" />}
                label="Started"
                value={formatTimestamp(deployment.startTime)}
              />
              {deployment.endTime && (
                <InfoRow 
                  icon={<Calendar className="h-4 w-4" />}
                  label="Completed"
                  value={formatTimestamp(deployment.endTime)}
                />
              )}
              <InfoRow 
                icon={<Clock className="h-4 w-4" />}
                label="Duration"
                value={calculateDuration(deployment.startTime, deployment.endTime)}
              />
              {isRunning && deployment.progress !== undefined && (
                <InfoRow 
                  icon={<Clock className="h-4 w-4" />}
                  label="Progress"
                  value={
                    <div className="flex items-center gap-2">
                      <div className="flex-1 h-2 bg-[var(--background-tertiary)] rounded-full overflow-hidden">
                        <div 
                          className="h-full bg-[var(--status-info)] transition-all duration-300"
                          style={{ width: `${deployment.progress}%` }}
                        />
                      </div>
                      <span className="text-sm">{deployment.progress}%</span>
                    </div>
                  }
                />
              )}
            </div>
          </Card>
        </div>

        {/* Current Step for Running Deployments */}
        {isRunning && deployment.currentStep && (
          <Card padding="lg">
            <h2 className="text-lg font-medium text-[var(--text-primary)] mb-2">
              Current Step
            </h2>
            <p className="text-[var(--text-secondary)]">
              {deployment.currentStep}
            </p>
          </Card>
        )}
      </div>
    </PageContainer>
  );
}

function InfoRow({ 
  icon, 
  label, 
  value 
}: { 
  icon: React.ReactNode; 
  label: string; 
  value: React.ReactNode;
}) {
  return (
    <div className="flex items-start gap-3">
      <div className="text-[var(--text-tertiary)] mt-0.5">
        {icon}
      </div>
      <div className="flex-1 min-w-0">
        <p className="text-sm text-[var(--text-secondary)]">{label}</p>
        <div className="text-sm text-[var(--text-primary)] mt-0.5">
          {value}
        </div>
      </div>
    </div>
  );
}
