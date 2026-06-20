'use client';

import React, { useState } from 'react';
import {
  CheckCircle2,
  Circle,
  Loader2,
  XCircle,
  ChevronDown,
  ChevronUp,
  X,
  Clock,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import type { Deployment, DeploymentStage } from '@/types';
import { STAGE_MESSAGES, type DeploymentStageType } from '@/types';

interface DeploymentProgressCardProps {
  deployment: Deployment;
  stages: DeploymentStage[];
  currentStage: string;
  logs?: string[];
  onCancel?: () => void;
  className?: string;
}

/**
 * Real-time deployment progress card shown in chat.
 * Displays detailed stage-by-stage progress with status icons.
 * Requirements: 16.2, 16.3, 16.4
 */
export function DeploymentProgressCard({
  deployment,
  stages,
  currentStage,
  logs = [],
  onCancel,
  className,
}: DeploymentProgressCardProps) {
  const [showLogs, setShowLogs] = useState(false);

  const isRunning = deployment.status === 'applying' || deployment.status === 'pending';
  const isFailed = deployment.status === 'failed';
  const isSucceeded = deployment.status === 'succeeded';

  const overallProgress = calculateProgress(stages);

  return (
    <div
      className={cn(
        'rounded-lg border overflow-hidden',
        isRunning && 'border-[var(--status-info)]',
        isFailed && 'border-[var(--status-error)]',
        isSucceeded && 'border-[var(--status-success)]',
        !isRunning && !isFailed && !isSucceeded && 'border-[var(--border-default)]',
        'bg-[var(--background-secondary)]',
        className
      )}
    >
      {/* Header */}
      <div className="px-4 py-3 border-b border-[var(--border-default)] bg-[var(--background-tertiary)]">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <StatusIcon status={deployment.status} />
            <div>
              <h4 className="text-sm font-medium text-[var(--text-primary)]">
                Deployment {deployment.deploymentId.slice(0, 8)}
              </h4>
              <p className="text-xs text-[var(--text-tertiary)]">
                {deployment.awsRegion} • {deployment.currentStep}
              </p>
            </div>
          </div>
          {isRunning && onCancel && (
            <Button
              variant="ghost"
              size="sm"
              onClick={onCancel}
              className="text-[var(--status-error)] hover:text-[var(--status-error)] hover:bg-[var(--status-error)]/10"
            >
              <X className="h-4 w-4 mr-1" />
              Cancel
            </Button>
          )}
        </div>

        {/* Progress bar */}
        <div className="mt-3">
          <div className="flex items-center justify-between text-xs text-[var(--text-tertiary)] mb-1">
            <span>Progress</span>
            <span>{overallProgress}%</span>
          </div>
          <div className="h-1.5 bg-[var(--background-primary)] rounded-full overflow-hidden">
            <div
              className={cn(
                'h-full rounded-full transition-all duration-500',
                isRunning && 'bg-[var(--status-info)] animate-pulse',
                isFailed && 'bg-[var(--status-error)]',
                isSucceeded && 'bg-[var(--status-success)]',
                !isRunning && !isFailed && !isSucceeded && 'bg-[var(--text-tertiary)]'
              )}
              style={{ width: `${overallProgress}%` }}
            />
          </div>
        </div>
      </div>

      {/* Stages */}
      <div className="px-4 py-3 space-y-2">
        {stages.map((stage, index) => (
          <StageItem
            key={stage.id}
            stage={stage}
            isActive={stage.name === currentStage}
            isLast={index === stages.length - 1}
          />
        ))}
      </div>

      {/* Expandable logs */}
      {logs.length > 0 && (
        <div className="border-t border-[var(--border-default)]">
          <button
            onClick={() => setShowLogs(!showLogs)}
            className="w-full px-4 py-2 flex items-center justify-between text-sm text-[var(--text-secondary)] hover:bg-[var(--background-hover)] transition-colors"
          >
            <span>View Logs ({logs.length} entries)</span>
            {showLogs ? (
              <ChevronUp className="h-4 w-4" />
            ) : (
              <ChevronDown className="h-4 w-4" />
            )}
          </button>
          {showLogs && (
            <div className="px-4 pb-3 max-h-48 overflow-y-auto">
              <pre className="text-xs font-mono text-[var(--text-tertiary)] whitespace-pre-wrap">
                {logs.join('\n')}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}


/**
 * Individual stage item with status icon and duration
 */
function StageItem({
  stage,
  isActive,
  isLast,
}: {
  stage: DeploymentStage;
  isActive: boolean;
  isLast: boolean;
}) {
  const getStatusIcon = () => {
    switch (stage.status) {
      case 'completed':
        return <CheckCircle2 className="h-4 w-4 text-[var(--status-success)]" />;
      case 'running':
        return <Loader2 className="h-4 w-4 text-[var(--status-info)] animate-spin" />;
      case 'failed':
        return <XCircle className="h-4 w-4 text-[var(--status-error)]" />;
      default:
        return <Circle className="h-4 w-4 text-[var(--text-tertiary)]" />;
    }
  };

  const formatDuration = (ms?: number) => {
    if (!ms) return null;
    if (ms < 1000) return `${ms}ms`;
    if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`;
    return `${Math.floor(ms / 60000)}m ${Math.floor((ms % 60000) / 1000)}s`;
  };

  return (
    <div className="flex items-start gap-3">
      {/* Status icon with connector line */}
      <div className="flex flex-col items-center">
        {getStatusIcon()}
        {!isLast && (
          <div
            className={cn(
              'w-px h-4 mt-1',
              stage.status === 'completed'
                ? 'bg-[var(--status-success)]'
                : 'bg-[var(--border-default)]'
            )}
          />
        )}
      </div>

      {/* Stage info */}
      <div className="flex-1 min-w-0 pb-2">
        <div className="flex items-center justify-between">
          <span
            className={cn(
              'text-sm',
              isActive
                ? 'text-[var(--text-primary)] font-medium'
                : stage.status === 'completed'
                ? 'text-[var(--text-secondary)]'
                : 'text-[var(--text-tertiary)]'
            )}
          >
            {stage.name}
          </span>
          {stage.duration && (
            <span className="flex items-center gap-1 text-xs text-[var(--text-tertiary)]">
              <Clock className="h-3 w-3" />
              {formatDuration(stage.duration)}
            </span>
          )}
        </div>
        {stage.details && (
          <p className="text-xs text-[var(--text-tertiary)] mt-0.5 truncate">
            {stage.details}
          </p>
        )}
      </div>
    </div>
  );
}

/**
 * Status icon for deployment header
 */
function StatusIcon({ status }: { status: Deployment['status'] }) {
  switch (status) {
    case 'succeeded':
      return (
        <div className="w-8 h-8 rounded-full bg-[var(--status-success)]/20 flex items-center justify-center">
          <CheckCircle2 className="h-4 w-4 text-[var(--status-success)]" />
        </div>
      );
    case 'failed':
    case 'rolled_back':
      return (
        <div className="w-8 h-8 rounded-full bg-[var(--status-error)]/20 flex items-center justify-center">
          <XCircle className="h-4 w-4 text-[var(--status-error)]" />
        </div>
      );
    case 'applying':
    case 'pending':
      return (
        <div className="w-8 h-8 rounded-full bg-[var(--status-info)]/20 flex items-center justify-center">
          <Loader2 className="h-4 w-4 text-[var(--status-info)] animate-spin" />
        </div>
      );
    default:
      return (
        <div className="w-8 h-8 rounded-full bg-[var(--text-tertiary)]/20 flex items-center justify-center">
          <Circle className="h-4 w-4 text-[var(--text-tertiary)]" />
        </div>
      );
  }
}

/**
 * Calculate overall progress percentage from stages
 */
function calculateProgress(stages: DeploymentStage[]): number {
  if (stages.length === 0) return 0;
  
  const completedCount = stages.filter((s) => s.status === 'completed').length;
  const runningCount = stages.filter((s) => s.status === 'running').length;
  
  // Running stages count as half complete
  const progress = ((completedCount + runningCount * 0.5) / stages.length) * 100;
  return Math.round(progress);
}

export default DeploymentProgressCard;
