'use client';

import * as React from 'react';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import type { Application } from '@/types';
import type { DeploymentPhase, DeploymentProgress } from './types';
import { Github, FileArchive, Clock, Layers, CheckCircle2, XCircle, Loader2 } from 'lucide-react';

interface ApplicationPreviewCardProps {
  application: Application;
  phase: DeploymentPhase;
  progress?: DeploymentProgress;
}

/**
 * Application preview card shown on the left side during deployment
 * Shows app info and countdown timer during deployment
 */
export function ApplicationPreviewCard({
  application,
  phase,
  progress,
}: ApplicationPreviewCardProps) {
  const [elapsedTime, setElapsedTime] = React.useState(0);

  // Timer for deployment duration
  React.useEffect(() => {
    if (phase !== 'deploying' || !progress?.startTime) {
      setElapsedTime(0);
      return;
    }

    const interval = setInterval(() => {
      const elapsed = Math.floor((Date.now() - progress.startTime.getTime()) / 1000);
      setElapsedTime(elapsed);
    }, 1000);

    return () => clearInterval(interval);
  }, [phase, progress?.startTime]);

  const formatTime = (seconds: number) => {
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
  };

  const activeEnvCount = application.environments.filter(
    (env) => env.status === 'active'
  ).length;

  return (
    <Card
      padding="none"
      className="relative overflow-hidden border-[var(--border-default)] bg-[var(--background-secondary)]"
    >
      {/* Subtle accent glow in the corner instead of a solid purple fill. */}
      <div
        className="pointer-events-none absolute -top-16 -right-16 h-40 w-40 rounded-full opacity-30 blur-3xl"
        style={{ background: 'radial-gradient(circle, var(--accent-purple), transparent 70%)' }}
      />

      <div className="relative p-5">
        {/* Header with source icon */}
        <div className="flex items-start gap-3 mb-4">
          <div className="w-10 h-10 rounded-lg bg-[var(--background-tertiary)] border border-[var(--border-default)] flex items-center justify-center flex-shrink-0">
            {application.sourceType === 'github' ? (
              <Github className="h-5 w-5 text-[var(--text-primary)]" />
            ) : (
              <FileArchive className="h-5 w-5 text-[var(--text-primary)]" />
            )}
          </div>
          <div className="min-w-0 flex-1">
            <h2 className="text-[15px] font-semibold text-[var(--text-primary)] truncate">
              {application.name}
            </h2>
            {application.sourceRepo && (
              <p className="text-xs text-[var(--text-tertiary)] truncate">
                {application.sourceRepo.owner}/{application.sourceRepo.repo}
              </p>
            )}
          </div>
        </div>

        {/* Status pill */}
        <div className="mb-4">
          <StatusIndicator phase={phase} />
        </div>

        {/* Deployment timer (shown during deployment) */}
        {phase === 'deploying' && progress && (
          <div className="mb-4 p-3 rounded-lg bg-[var(--background-tertiary)] border border-[var(--border-default)]">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs text-[var(--text-tertiary)]">Elapsed</span>
              <span className="text-lg font-mono font-semibold text-[var(--text-primary)] tabular-nums">
                {formatTime(elapsedTime)}
              </span>
            </div>
            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-[11px]">
                <span className="text-[var(--text-secondary)] truncate pr-2">{progress.currentStep}</span>
                <span className="text-[var(--text-primary)] font-mono tabular-nums">{progress.progress ?? 0}%</span>
              </div>
              <div className="h-1 bg-[var(--background-primary)] rounded-full overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-[var(--accent-blue)] to-[var(--accent-purple)] rounded-full transition-all duration-500"
                  style={{ width: `${progress.progress ?? 0}%` }}
                />
              </div>
            </div>
            {progress.estimatedTimeRemaining && (
              <p className="text-[11px] text-[var(--text-tertiary)] mt-2">
                ~{Math.ceil(progress.estimatedTimeRemaining / 60)} min remaining
              </p>
            )}
          </div>
        )}

        {/* App info footer */}
        <div className="pt-3 border-t border-[var(--border-default)] space-y-2">
          <div className="flex items-center gap-2">
            <Badge variant="neutral" className="text-[10px]">{application.techStack}</Badge>
          </div>
          <div className="flex items-center gap-3 text-[11px] text-[var(--text-tertiary)]">
            <span className="flex items-center gap-1">
              <Layers className="h-3 w-3" />
              {activeEnvCount}/{application.environments.length} active
            </span>
            <span className="flex items-center gap-1">
              <Clock className="h-3 w-3" />
              {getRelativeTime(application.updatedAt)}
            </span>
          </div>
        </div>
      </div>
    </Card>
  );
}

function StatusIndicator({ phase }: { phase: DeploymentPhase }) {
  switch (phase) {
    case 'configure':
      return (
        <span className="inline-flex items-center gap-1.5 px-2 py-1 rounded-full bg-[var(--accent-purple)]/10 text-[var(--accent-purple)] text-[11px] font-medium">
          <span className="w-1.5 h-1.5 rounded-full bg-[var(--accent-purple)]" />
          Ready to deploy
        </span>
      );
    case 'deploying':
      return (
        <span className="inline-flex items-center gap-1.5 px-2 py-1 rounded-full bg-[var(--accent-blue)]/10 text-[var(--accent-blue)] text-[11px] font-medium">
          <Loader2 className="h-3 w-3 animate-spin" />
          Deploying
        </span>
      );
    case 'completed':
      return (
        <span className="inline-flex items-center gap-1.5 px-2 py-1 rounded-full bg-[var(--status-success)]/10 text-[var(--status-success)] text-[11px] font-medium">
          <CheckCircle2 className="h-3 w-3" />
          Deployment successful
        </span>
      );
    case 'failed':
      return (
        <span className="inline-flex items-center gap-1.5 px-2 py-1 rounded-full bg-[var(--status-error)]/10 text-[var(--status-error)] text-[11px] font-medium">
          <XCircle className="h-3 w-3" />
          Deployment failed
        </span>
      );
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

ApplicationPreviewCard.displayName = 'ApplicationPreviewCard';
