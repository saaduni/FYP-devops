'use client';

import * as React from 'react';
import { cn } from '@/lib/utils';
import type { DeploymentStatus } from '@/types';
import { Check, Loader2, Circle, X, AlertTriangle } from 'lucide-react';

export interface DeploymentTimelineProps {
  status: DeploymentStatus;
  currentStep?: string;
  progress?: number;
}

interface TimelineStep {
  id: string;
  name: string;
  description: string;
}

const DEPLOYMENT_STEPS: TimelineStep[] = [
  { id: 'pending', name: 'Pending', description: 'Deployment queued and waiting to start' },
  { id: 'initializing', name: 'Initializing', description: 'Setting up deployment environment' },
  { id: 'building', name: 'Building', description: 'Building Terraform configuration' },
  { id: 'validating', name: 'Validating', description: 'Validating infrastructure plan' },
  { id: 'approval', name: 'Approval', description: 'Cost approval gate' },
  { id: 'applying', name: 'Applying', description: 'Provisioning infrastructure resources' },
  { id: 'deploying', name: 'Deploying', description: 'Deploying application code' },
  { id: 'verifying', name: 'Verifying', description: 'Running health checks' },
  { id: 'completed', name: 'Completed', description: 'Deployment finished' },
];

/**
 * Get the current step index based on status and current step
 */
function getCurrentStepIndex(status: DeploymentStatus, currentStep?: string): number {
  if (status === 'succeeded' || status === 'completed') return DEPLOYMENT_STEPS.length - 1;
  if (status === 'failed' || status === 'rolled_back') {
    // Find the step where it failed based on currentStep
    const stepIndex = DEPLOYMENT_STEPS.findIndex(s => 
      currentStep?.toLowerCase().includes(s.id) || 
      currentStep?.toLowerCase().includes(s.name.toLowerCase())
    );
    return stepIndex >= 0 ? stepIndex : 5; // Default to applying step
  }
  if (status === 'pending_approval') return 4; // Approval step
  if (status === 'pending') return 0;
  if (status === 'draft') return -1;
  
  // For applying status, try to determine step from currentStep
  if (currentStep) {
    const stepIndex = DEPLOYMENT_STEPS.findIndex(s => 
      currentStep.toLowerCase().includes(s.id) || 
      currentStep.toLowerCase().includes(s.name.toLowerCase())
    );
    if (stepIndex >= 0) return stepIndex;
  }
  
  return 5; // Default to applying step
}

/**
 * Visual progress stepper for deployment stages
 * Shows Pending → Applying → Succeeded/Failed with animated indicator for current step
 * Requirements: 7.3
 */
export function DeploymentTimeline({
  status,
  currentStep,
  progress = 0,
}: DeploymentTimelineProps) {
  const currentStepIndex = getCurrentStepIndex(status, currentStep);
  const isFailed = status === 'failed';
  const isRolledBack = status === 'rolled_back';
  const isPaused = status === 'pending_approval';

  return (
    <div className="space-y-4">
      {/* Progress Bar */}
      <div className="relative">
        <div className="h-2 bg-[var(--background-tertiary)] rounded-full overflow-hidden">
          <div 
            className={cn(
              "h-full transition-all duration-500",
              isFailed || isRolledBack 
                ? "bg-[var(--status-error)]" 
                : status === 'succeeded'
                  ? "bg-[var(--status-success)]"
                  : "bg-[var(--status-info)]"
            )}
            style={{ 
              width: status === 'succeeded' 
                ? '100%' 
                : `${Math.max(progress, (currentStepIndex / (DEPLOYMENT_STEPS.length - 1)) * 100)}%` 
            }}
          />
        </div>
      </div>

      {/* Steps */}
      <div className="relative">
        <div className="flex justify-between">
          {DEPLOYMENT_STEPS.map((step, index) => {
            const isCompleted = index < currentStepIndex || status === 'succeeded';
            const isCurrent = index === currentStepIndex && status !== 'succeeded';
            const isFailedStep = (isFailed || isRolledBack) && index === currentStepIndex;
            const isPausedStep = isPaused && index === currentStepIndex;
            const isPending = index > currentStepIndex;

            return (
              <div 
                key={step.id}
                className="flex flex-col items-center"
                style={{ width: `${100 / DEPLOYMENT_STEPS.length}%` }}
              >
                {/* Step Icon */}
                <div 
                  className={cn(
                    "w-8 h-8 rounded-full flex items-center justify-center transition-all",
                    isCompleted && "bg-[var(--status-success)] text-white",
                    isCurrent && !isFailedStep && !isPausedStep && "bg-[var(--status-info)] text-white",
                    isPausedStep && "bg-amber-500 text-white",
                    isFailedStep && "bg-[var(--status-error)] text-white",
                    isPending && "bg-[var(--background-tertiary)] text-[var(--text-tertiary)]"
                  )}
                >
                  {isCompleted && <Check className="h-4 w-4" />}
                  {isCurrent && !isFailedStep && !isPausedStep && (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  )}
                  {isPausedStep && <AlertTriangle className="h-4 w-4" />}
                  {isFailedStep && <X className="h-4 w-4" />}
                  {isPending && <Circle className="h-3 w-3" />}
                </div>

                {/* Step Label */}
                <p 
                  className={cn(
                    "text-xs mt-2 text-center",
                    isCompleted && "text-[var(--status-success)]",
                    isCurrent && !isFailedStep && !isPausedStep && "text-[var(--status-info)] font-medium",
                    isPausedStep && "text-amber-500 font-medium",
                    isFailedStep && "text-[var(--status-error)] font-medium",
                    isPending && "text-[var(--text-tertiary)]"
                  )}
                >
                  {step.name}
                </p>
              </div>
            );
          })}
        </div>
      </div>

      {/* Current Step Description */}
      {currentStep && (
        <div className="mt-4 p-3 rounded-lg bg-[var(--background-tertiary)]">
          <p className="text-sm text-[var(--text-secondary)]">
            <span className="font-medium text-[var(--text-primary)]">Current: </span>
            {currentStep}
          </p>
        </div>
      )}
    </div>
  );
}

DeploymentTimeline.displayName = 'DeploymentTimeline';
