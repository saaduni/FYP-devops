'use client';

import * as React from 'react';
import Link from 'next/link';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { deleteApplication } from '@/lib/actions/applications';
import type { Application } from '@/types';
import { resolveDeploymentDisplay, type DisplayState } from '@/lib/deployment-truth';
import { useApplicationEvents, type ApplicationEventMessage } from '@/hooks';
import {
  MoreHorizontal,
  Edit,
  Trash2,
  Rocket,
  Github,
  FileArchive,
  Clock,
  ExternalLink,
  AlertCircle,
  ArrowRight,
  Loader2,
} from 'lucide-react';
import * as DropdownMenu from '@radix-ui/react-dropdown-menu';

export interface ApplicationCardProps {
  application: Application;
  variant?: 'grid' | 'list';
  onDelete?: () => void;
}

interface LiveDeploymentState {
  status: string;
  progress: number;
  currentStep: string;
  deploymentId: string | null;
}

/**
 * Application card with real-time WebSocket deployment updates.
 *
 * Each card subscribes to its own per-app event stream so progress,
 * status, and the live progress bar all update without any page refresh.
 */
export function ApplicationCard({
  application,
  variant = 'grid',
  onDelete,
}: ApplicationCardProps) {
  const [isDeleting, setIsDeleting] = React.useState(false);
  const [showDeleteConfirm, setShowDeleteConfirm] = React.useState(false);

  // ── live deployment state (overrides server-derived display when active) ──
  const [live, setLive] = React.useState<LiveDeploymentState | null>(() => {
    // Seed from server data so the card is correct on first paint
    const d = resolveDeploymentDisplay(application);
    if (d.hasActiveDeployment && d.activeDeployment) {
      return {
        status: d.activeDeployment.status ?? 'in_progress',
        progress: (d.activeDeployment as { progress?: number }).progress ?? 0,
        currentStep: (d.activeDeployment as { currentStep?: string }).currentStep ?? 'Deploying…',
        deploymentId: d.activeDeployment.deploymentId ?? null,
      };
    }
    return null;
  });

  const handleEvent = React.useCallback((event: ApplicationEventMessage) => {
    if (!event?.type) return;

    if (event.type === 'app_deployment_started') {
      setLive({
        status: event.status ?? 'in_progress',
        progress: event.progress ?? 0,
        currentStep: event.current_step ?? 'Starting deployment…',
        deploymentId: event.deployment_id ?? null,
      });
      return;
    }

    if (event.type === 'app_status_update') {
      setLive((prev) => ({
        status: event.status ?? prev?.status ?? 'in_progress',
        progress: event.progress ?? prev?.progress ?? 0,
        currentStep: event.current_step ?? prev?.currentStep ?? '',
        deploymentId: event.deployment_id ?? prev?.deploymentId ?? null,
      }));
      return;
    }

    if (event.type === 'app_deployment_completed') {
      // Keep the final state briefly so the card shows 100%, then clear
      setLive((prev) =>
        prev
          ? {
              ...prev,
              status: event.status ?? 'succeeded',
              progress: 100,
              currentStep: event.status === 'failed' ? 'Deployment failed' : 'Deployment complete',
            }
          : null,
      );
      // Clear live state after 4 s so the card reverts to normal display
      setTimeout(() => setLive(null), 4000);
      return;
    }
  }, []);

  useApplicationEvents({
    appId: application.appId,
    onEvent: handleEvent,
  });

  const display = React.useMemo(
    () => resolveDeploymentDisplay(application),
    [application],
  );

  const isActivelyDeploying = live !== null && live.status !== 'succeeded' && live.status !== 'completed' && live.status !== 'failed';

  const displayTimestamp =
    display.activeDeployment?.createdAt ||
    display.lastDeployedAt ||
    application.updatedAt;
  const lastDeployedLabel = getRelativeTime(displayTimestamp);

  const handleDelete = async () => {
    setIsDeleting(true);
    try {
      await deleteApplication(application.appId);
      onDelete?.();
    } catch (error) {
      console.error('Failed to delete application:', error);
    } finally {
      setIsDeleting(false);
      setShowDeleteConfirm(false);
    }
  };

  if (variant === 'list') {
    return (
      <Card hover padding="none" className="overflow-hidden">
        <div className="flex items-center p-4 gap-4">
          <div className="flex-shrink-0">
            <SourceIcon sourceType={application.sourceType} />
          </div>

          <Link
            href={`/applications/${application.appId}`}
            className="flex-1 min-w-0"
          >
            <div className="flex items-center gap-3">
              <h3 className="text-sm font-medium text-[var(--text-primary)] truncate">
                {application.name}
              </h3>
              <Badge variant="neutral" className="text-[10px]">
                {application.techStack}
              </Badge>
              {application.isFullstack && <FullstackBadge />}
            </div>
            {application.description && (
              <p className="text-xs text-[var(--text-secondary)] truncate mt-1">
                {application.description}
              </p>
            )}
            {/* Live current step */}
            {isActivelyDeploying && live?.currentStep && (
              <p className="text-xs text-blue-400 truncate mt-1 flex items-center gap-1">
                <Loader2 className="h-3 w-3 animate-spin flex-shrink-0" />
                {live.currentStep}
              </p>
            )}
          </Link>

          {/* Status */}
          <div className="hidden sm:flex items-center gap-2">
            <LiveStatusBadge display={display} live={live} isActivelyDeploying={isActivelyDeploying} />
            {display.hasFailureBadge && !display.hasActiveDeployment && !isActivelyDeploying && (
              <FailureBadge />
            )}
          </div>

          {display.productionUrl && (
            <ProductionLink href={display.productionUrl} />
          )}

          <div className="hidden md:flex items-center gap-4 text-xs text-[var(--text-tertiary)]">
            <span className="flex items-center gap-1">
              <Clock className="h-3 w-3" />
              {lastDeployedLabel}
            </span>
          </div>

          <ResumeAction display={display} isActivelyDeploying={isActivelyDeploying} appId={application.appId} liveDeploymentId={live?.deploymentId} />

          <ActionsDropdown
            application={application}
            onDeleteClick={() => setShowDeleteConfirm(true)}
          />
        </div>

        {/* Inline live progress bar for list variant */}
        {isActivelyDeploying && (
          <div className="h-0.5 bg-[var(--background-tertiary)]">
            <div
              className="h-full bg-gradient-to-r from-blue-500 to-purple-500 transition-all duration-700 ease-out"
              style={{ width: `${Math.max(live?.progress ?? 0, 3)}%` }}
            />
          </div>
        )}

        {showDeleteConfirm && (
          <DeleteConfirmation
            appName={application.name}
            isDeleting={isDeleting}
            onConfirm={handleDelete}
            onCancel={() => setShowDeleteConfirm(false)}
          />
        )}
      </Card>
    );
  }

  // ── Grid variant ────────────────────────────────────────────────────────
  return (
    <Card hover padding="none" className="overflow-hidden flex flex-col relative">
      <div className="p-4 flex-1">
        <div className="flex items-start justify-between mb-3">
          <div className="flex items-center gap-2 min-w-0">
            <SourceIcon sourceType={application.sourceType} />
            <Link
              href={`/applications/${application.appId}`}
              className="min-w-0"
            >
              <h3 className="text-sm font-medium text-[var(--text-primary)] truncate hover:text-[var(--accent-blue)] transition-colors">
                {application.name}
              </h3>
            </Link>
          </div>
          <ActionsDropdown
            application={application}
            onDeleteClick={() => setShowDeleteConfirm(true)}
          />
        </div>

        {application.description && (
          <p className="text-xs text-[var(--text-secondary)] line-clamp-2 mb-3">
            {application.description}
          </p>
        )}

        <div className="flex items-center gap-1.5 flex-wrap mb-3">
          <Badge variant="neutral" className="text-[10px]">
            {application.techStack}
          </Badge>
          {application.isFullstack && <FullstackBadge />}
          <LiveStatusBadge display={display} live={live} isActivelyDeploying={isActivelyDeploying} />
          {display.hasFailureBadge && !display.hasActiveDeployment && !isActivelyDeploying && (
            <FailureBadge />
          )}
          {display.activeDeploymentCount > 1 && !isActivelyDeploying && (
            <Badge variant="info" className="text-[10px]">
              {display.activeDeploymentCount} runs
            </Badge>
          )}
        </div>

        {/* URL / deployment status area */}
        {display.productionUrl ? (
          <ProductionLink href={display.productionUrl} />
        ) : isActivelyDeploying ? (
          <div className="space-y-1.5">
            <p className="text-xs text-blue-400 flex items-center gap-1.5">
              <Loader2 className="h-3 w-3 animate-spin flex-shrink-0" />
              <span className="truncate">{live?.currentStep ?? 'Deploying…'}</span>
            </p>
            {/* Live progress bar inside card body */}
            <div className="h-1.5 bg-[var(--background-tertiary)] rounded-full overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-blue-500 to-purple-500 rounded-full transition-all duration-700 ease-out"
                style={{ width: `${Math.max(live?.progress ?? 0, 3)}%` }}
              />
            </div>
            <p className="text-[10px] text-[var(--text-tertiary)]">
              {live?.progress ?? 0}% complete
            </p>
          </div>
        ) : display.isEmpty ? (
          <p className="text-xs text-[var(--text-tertiary)]">Not yet deployed</p>
        ) : (
          <p className="text-xs text-[var(--text-tertiary)]">No production URL</p>
        )}
      </div>

      <div className="px-4 py-3 border-t border-[var(--border-default)] bg-[var(--background-tertiary)] flex items-center justify-between gap-2">
        <span className="flex items-center gap-1 text-xs text-[var(--text-tertiary)]">
          <Clock className="h-3 w-3" />
          {lastDeployedLabel}
        </span>
        <ResumeAction display={display} isActivelyDeploying={isActivelyDeploying} appId={application.appId} liveDeploymentId={live?.deploymentId} />
      </div>

      {/* Animated top border when deploying */}
      {isActivelyDeploying && (
        <div className="absolute top-0 left-0 right-0 h-0.5 bg-gradient-to-r from-blue-500 via-purple-500 to-blue-500 animate-pulse" />
      )}

      {showDeleteConfirm && (
        <DeleteConfirmation
          appName={application.name}
          isDeleting={isDeleting}
          onConfirm={handleDelete}
          onCancel={() => setShowDeleteConfirm(false)}
        />
      )}
    </Card>
  );
}

// ── Sub-components ────────────────────────────────────────────────────────────

function LiveStatusBadge({
  display,
  live,
  isActivelyDeploying,
}: {
  display: DisplayState;
  live: LiveDeploymentState | null;
  isActivelyDeploying: boolean;
}) {
  if (isActivelyDeploying) {
    return (
      <Badge variant="info" dot className="text-[10px]">
        Deploying {live?.progress ? `${live.progress}%` : ''}
      </Badge>
    );
  }
  if (live?.status === 'succeeded' || live?.status === 'completed') {
    return (
      <Badge variant="success" className="text-[10px]">
        Deployed ✓
      </Badge>
    );
  }
  if (live?.status === 'failed') {
    return (
      <Badge variant="error" className="text-[10px]">
        Failed
      </Badge>
    );
  }
  if (display.hasActiveDeployment) {
    return (
      <Badge variant="info" dot className="text-[10px]">
        Deploying
      </Badge>
    );
  }
  if (display.isEmpty) {
    return (
      <Badge variant="neutral" className="text-[10px]">
        Not deployed
      </Badge>
    );
  }
  return (
    <Badge
      variant={display.badge.variant}
      dot={display.badge.live}
      className="text-[10px]"
    >
      {display.label}
    </Badge>
  );
}

function FailureBadge() {
  return (
    <Badge variant="error" className="text-[10px] gap-1">
      <AlertCircle className="h-3 w-3" />
      Last run failed
    </Badge>
  );
}

function FullstackBadge() {
  return (
    <Badge variant="info" className="text-[10px]" aria-label="Fullstack application">
      Fullstack
    </Badge>
  );
}

function ProductionLink({ href }: { href: string }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1 text-xs text-[var(--accent-blue)] hover:underline truncate max-w-full"
      onClick={(e) => e.stopPropagation()}
    >
      <ExternalLink className="h-3 w-3 flex-shrink-0" />
      <span className="truncate">{href.replace(/^https?:\/\//, '')}</span>
    </a>
  );
}

function ResumeAction({
  display,
  isActivelyDeploying,
  appId,
  liveDeploymentId,
}: {
  display: DisplayState;
  isActivelyDeploying: boolean;
  appId: string;
  liveDeploymentId?: string | null;
}) {
  if (isActivelyDeploying) {
    const href = liveDeploymentId
      ? `/deployments/${liveDeploymentId}`
      : `/applications/${appId}?tab=deployments`;
    return (
      <Button asChild variant="ghost" size="sm" className="h-7 text-xs text-blue-400">
        <Link href={href}>
          View live
          <ArrowRight className="h-3 w-3 ml-1" />
        </Link>
      </Button>
    );
  }
  if (display.hasActiveDeployment) {
    return (
      <Button asChild variant="ghost" size="sm" className="h-7 text-xs">
        <Link href={display.resumeHref}>
          Resume
          <ArrowRight className="h-3 w-3 ml-1" />
        </Link>
      </Button>
    );
  }
  if (display.hasFailureBadge) {
    return (
      <Button asChild variant="ghost" size="sm" className="h-7 text-xs">
        <Link href={display.resumeHref}>View failure</Link>
      </Button>
    );
  }
  return null;
}

function SourceIcon({ sourceType }: { sourceType: 'github' | 'zip' }) {
  if (sourceType === 'github') {
    return (
      <div className="w-8 h-8 rounded-md bg-[var(--background-tertiary)] flex items-center justify-center">
        <Github className="h-4 w-4 text-[var(--text-secondary)]" />
      </div>
    );
  }
  return (
    <div className="w-8 h-8 rounded-md bg-[var(--background-tertiary)] flex items-center justify-center">
      <FileArchive className="h-4 w-4 text-[var(--text-secondary)]" />
    </div>
  );
}

function ActionsDropdown({
  application,
  onDeleteClick,
}: {
  application: Application;
  onDeleteClick: () => void;
}) {
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <Button
          variant="ghost"
          size="icon"
          className="h-8 w-8"
          aria-label="Application actions"
        >
          <MoreHorizontal className="h-4 w-4" />
        </Button>
      </DropdownMenu.Trigger>

      <DropdownMenu.Portal>
        <DropdownMenu.Content
          className="min-w-[160px] bg-[var(--background-secondary)] border border-[var(--border-default)] rounded-md p-1 shadow-lg z-50"
          sideOffset={5}
          align="end"
        >
          <DropdownMenu.Item asChild>
            <Link
              href={`/applications/${application.appId}/deploy`}
              className="flex items-center gap-2 px-3 py-2 text-sm text-[var(--text-primary)] rounded hover:bg-[var(--background-hover)] cursor-pointer outline-none"
            >
              <Rocket className="h-4 w-4" />
              Deploy
            </Link>
          </DropdownMenu.Item>

          <DropdownMenu.Item asChild>
            <Link
              href={`/applications/${application.appId}/settings`}
              className="flex items-center gap-2 px-3 py-2 text-sm text-[var(--text-primary)] rounded hover:bg-[var(--background-hover)] cursor-pointer outline-none"
            >
              <Edit className="h-4 w-4" />
              Edit
            </Link>
          </DropdownMenu.Item>

          <DropdownMenu.Separator className="h-px bg-[var(--border-default)] my-1" />

          <DropdownMenu.Item
            className="flex items-center gap-2 px-3 py-2 text-sm text-[var(--status-error)] rounded hover:bg-[var(--status-error)]/10 cursor-pointer outline-none"
            onClick={onDeleteClick}
          >
            <Trash2 className="h-4 w-4" />
            Delete
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

function DeleteConfirmation({
  appName,
  isDeleting,
  onConfirm,
  onCancel,
}: {
  appName: string;
  isDeleting: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  return (
    <div className="absolute inset-0 bg-[var(--background-secondary)]/95 backdrop-blur-sm flex items-center justify-center p-4 z-10">
      <div className="text-center">
        <p className="text-sm text-[var(--text-primary)] mb-3">
          Delete <strong>{appName}</strong>?
        </p>
        <div className="flex items-center gap-2 justify-center">
          <Button variant="ghost" size="sm" onClick={onCancel} disabled={isDeleting}>
            Cancel
          </Button>
          <Button
            variant="danger"
            size="sm"
            onClick={onConfirm}
            loading={isDeleting}
          >
            Delete
          </Button>
        </div>
      </div>
    </div>
  );
}

function getRelativeTime(dateString: string): string {
  if (!dateString) return 'just now';
  const date = new Date(dateString);
  if (Number.isNaN(date.getTime())) return 'just now';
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

ApplicationCard.displayName = 'ApplicationCard';
