'use client';

import * as React from 'react';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { 
  User, 
  Calendar, 
  Target, 
  Clock,
  GitBranch
} from 'lucide-react';
import type { DeploymentPlan, PlanStatus } from '@/types';

interface PlanSummaryProps {
  plan: DeploymentPlan;
  applicationName: string;
  environmentName: string;
}

/**
 * Format date to readable string
 */
function formatDate(dateString: string): string {
  const date = new Date(dateString);
  return date.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

/**
 * Get time ago string
 */
function getTimeAgo(dateString: string): string {
  const date = new Date(dateString);
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffMins = Math.floor(diffMs / 60000);
  const diffHours = Math.floor(diffMins / 60);
  const diffDays = Math.floor(diffHours / 24);

  if (diffMins < 1) return 'Just now';
  if (diffMins < 60) return `${diffMins}m ago`;
  if (diffHours < 24) return `${diffHours}h ago`;
  return `${diffDays}d ago`;
}

/**
 * Get status badge variant
 */
function getStatusVariant(status: PlanStatus): 'success' | 'warning' | 'error' | 'info' | 'neutral' {
  switch (status) {
    case 'approved':
      return 'success';
    case 'ready_for_approval':
      return 'info';
    case 'draft':
      return 'warning';
    case 'obsolete':
      return 'neutral';
    default:
      return 'neutral';
  }
}

/**
 * Get human-readable status label
 */
function getStatusLabel(status: PlanStatus): string {
  switch (status) {
    case 'approved':
      return 'Approved';
    case 'ready_for_approval':
      return 'Ready for Approval';
    case 'draft':
      return 'Draft';
    case 'obsolete':
      return 'Obsolete';
    default:
      return status;
  }
}

/**
 * PlanSummary Component
 * Displays plan metadata including status, creator, target, and timestamps
 * Requirements: 6.1
 */
export function PlanSummary({
  plan,
  applicationName,
  environmentName,
}: PlanSummaryProps) {
  return (
    <Card padding="none" className="overflow-hidden">
      {/* Header */}
      <div className="px-4 py-3 border-b border-[var(--border-default)] bg-[var(--background-tertiary)]">
        <h3 className="text-sm font-medium text-[var(--text-primary)]">
          Plan Summary
        </h3>
      </div>

      {/* Content */}
      <div className="p-4 space-y-4">
        {/* Status */}
        <div className="flex items-center justify-between">
          <span className="text-sm text-[var(--text-secondary)]">Status</span>
          <Badge 
            variant={getStatusVariant(plan.status)}
            dot={plan.status === 'ready_for_approval'}
          >
            {getStatusLabel(plan.status)}
          </Badge>
        </div>

        {/* Target Application */}
        <div className="flex items-start gap-3">
          <Target className="h-4 w-4 text-[var(--text-tertiary)] mt-0.5" />
          <div className="flex-1 min-w-0">
            <p className="text-xs text-[var(--text-tertiary)]">Target</p>
            <p className="text-sm text-[var(--text-primary)] truncate">
              {applicationName}
            </p>
            <p className="text-xs text-[var(--text-secondary)]">
              {environmentName}
            </p>
          </div>
        </div>

        {/* Creator */}
        <div className="flex items-start gap-3">
          <User className="h-4 w-4 text-[var(--text-tertiary)] mt-0.5" />
          <div className="flex-1 min-w-0">
            <p className="text-xs text-[var(--text-tertiary)]">Requested by</p>
            <p className="text-sm text-[var(--text-primary)] truncate">
              {plan.requestedByUserId}
            </p>
          </div>
        </div>

        {/* Session ID (if linked to chat) */}
        {plan.sessionId && (
          <div className="flex items-start gap-3">
            <GitBranch className="h-4 w-4 text-[var(--text-tertiary)] mt-0.5" />
            <div className="flex-1 min-w-0">
              <p className="text-xs text-[var(--text-tertiary)]">Chat Session</p>
              <p className="text-sm text-[var(--text-primary)] font-mono truncate">
                {plan.sessionId.slice(0, 8)}...
              </p>
            </div>
          </div>
        )}

        {/* Created At */}
        <div className="flex items-start gap-3">
          <Calendar className="h-4 w-4 text-[var(--text-tertiary)] mt-0.5" />
          <div className="flex-1 min-w-0">
            <p className="text-xs text-[var(--text-tertiary)]">Created</p>
            <p className="text-sm text-[var(--text-primary)]">
              {formatDate(plan.createdAt)}
            </p>
          </div>
        </div>

        {/* Time Ago */}
        <div className="flex items-start gap-3">
          <Clock className="h-4 w-4 text-[var(--text-tertiary)] mt-0.5" />
          <div className="flex-1 min-w-0">
            <p className="text-xs text-[var(--text-tertiary)]">Age</p>
            <p className="text-sm text-[var(--text-primary)]">
              {getTimeAgo(plan.createdAt)}
            </p>
          </div>
        </div>

        {/* Plan ID */}
        <div className="pt-3 border-t border-[var(--border-default)]">
          <p className="text-xs text-[var(--text-tertiary)]">Plan ID</p>
          <p className="text-xs text-[var(--text-secondary)] font-mono mt-1 break-all">
            {plan.planId}
          </p>
        </div>
      </div>
    </Card>
  );
}

PlanSummary.displayName = 'PlanSummary';
