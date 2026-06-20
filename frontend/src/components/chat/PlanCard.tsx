'use client';

import React from 'react';
import {
  FileCode,
  DollarSign,
  Server,
  Database,
  HardDrive,
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import type { DeploymentPlan } from '@/types';

interface PlanCardProps {
  plan: DeploymentPlan;
  onReview: () => void;
  onApprove?: () => void;
  className?: string;
}

/**
 * Inline deployment plan preview in chat.
 * Shows cost estimate, resource summary, action buttons.
 * Requirements: 5.5
 */
export function PlanCard({
  plan,
  onReview,
  onApprove,
  className,
}: PlanCardProps) {
  const resourceSummary = getResourceSummary(plan);
  const hasWarnings = plan.warnings.length > 0;
  const exceedsLimits = plan.tierCheckStatus === 'exceeds_limits';

  return (
    <div
      className={cn(
        'rounded-lg border border-[var(--border-default)] overflow-hidden',
        'bg-gradient-to-br from-[var(--background-secondary)] to-[var(--background-tertiary)]',
        className
      )}
    >
      {/* Header with gradient accent */}
      <div className="relative px-4 py-3 border-b border-[var(--border-default)]">
        <div className="absolute inset-x-0 top-0 h-0.5 bg-gradient-to-r from-[var(--accent-purple)] to-[var(--accent-blue)]" />
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <FileCode className="h-4 w-4 text-[var(--accent-purple)]" />
            <span className="text-sm font-medium text-[var(--text-primary)]">
              Deployment Plan
            </span>
          </div>
          <PlanStatusBadge status={plan.status} />
        </div>
      </div>

      {/* Cost estimate */}
      <div className="px-4 py-3 border-b border-[var(--border-default)]">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <DollarSign className="h-4 w-4 text-[var(--status-success)]" />
            <span className="text-sm text-[var(--text-secondary)]">
              Estimated Monthly Cost
            </span>
          </div>
          <span className="text-lg font-semibold text-[var(--text-primary)]">
            ${plan.costEstimateUsd.toFixed(2)}
          </span>
        </div>
        
        {/* Cost breakdown */}
        {plan.costBreakdown.length > 0 && (
          <div className="mt-2 space-y-1">
            {plan.costBreakdown.slice(0, 3).map((item) => (
              <div
                key={item.service}
                className="flex items-center justify-between text-xs"
              >
                <span className="text-[var(--text-tertiary)]">{item.service}</span>
                <span className="text-[var(--text-secondary)]">
                  ${item.amount.toFixed(2)}
                </span>
              </div>
            ))}
            {plan.costBreakdown.length > 3 && (
              <span className="text-xs text-[var(--text-tertiary)]">
                +{plan.costBreakdown.length - 3} more services
              </span>
            )}
          </div>
        )}
      </div>

      {/* Resource summary */}
      <div className="px-4 py-3 border-b border-[var(--border-default)]">
        <p className="text-xs text-[var(--text-tertiary)] mb-2">Resources</p>
        <div className="flex flex-wrap gap-2">
          {resourceSummary.compute > 0 && (
            <ResourceBadge
              icon={Server}
              label={`${resourceSummary.compute} Compute`}
            />
          )}
          {resourceSummary.database > 0 && (
            <ResourceBadge
              icon={Database}
              label={`${resourceSummary.database} Database`}
            />
          )}
          {resourceSummary.storage > 0 && (
            <ResourceBadge
              icon={HardDrive}
              label={`${resourceSummary.storage} Storage`}
            />
          )}
        </div>
      </div>

      {/* Warnings */}
      {(hasWarnings || exceedsLimits) && (
        <div className="px-4 py-3 border-b border-[var(--border-default)] bg-[var(--status-warning)]/5">
          <div className="flex items-start gap-2">
            <AlertTriangle className="h-4 w-4 text-[var(--status-warning)] flex-shrink-0 mt-0.5" />
            <div className="space-y-1">
              {exceedsLimits && (
                <p className="text-xs text-[var(--status-warning)]">
                  This plan exceeds your subscription tier limits
                </p>
              )}
              {plan.warnings.slice(0, 2).map((warning, index) => (
                <p key={index} className="text-xs text-[var(--text-secondary)]">
                  {warning}
                </p>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Actions */}
      <div className="px-4 py-3 flex items-center gap-2">
        <Button
          variant="secondary"
          size="sm"
          onClick={onReview}
          className="flex-1"
        >
          <ExternalLink className="h-3 w-3 mr-1" />
          Review Plan
        </Button>
        {onApprove && plan.status === 'ready_for_approval' && !exceedsLimits && (
          <Button
            variant="primary"
            size="sm"
            onClick={onApprove}
            className="flex-1"
          >
            <CheckCircle2 className="h-3 w-3 mr-1" />
            Approve
          </Button>
        )}
      </div>
    </div>
  );
}


/**
 * Plan status badge
 */
function PlanStatusBadge({ status }: { status: DeploymentPlan['status'] }) {
  const config = {
    draft: { variant: 'neutral' as const, label: 'Draft' },
    ready_for_approval: { variant: 'warning' as const, label: 'Pending Approval' },
    approved: { variant: 'success' as const, label: 'Approved' },
    obsolete: { variant: 'neutral' as const, label: 'Obsolete' },
  };

  const { variant, label } = config[status];

  return <Badge variant={variant}>{label}</Badge>;
}

/**
 * Resource badge with icon
 */
function ResourceBadge({
  icon: Icon,
  label,
}: {
  icon: React.ComponentType<{ className?: string }>;
  label: string;
}) {
  return (
    <div className="inline-flex items-center gap-1.5 px-2 py-1 rounded-md bg-[var(--background-primary)] border border-[var(--border-default)]">
      <Icon className="h-3 w-3 text-[var(--text-tertiary)]" />
      <span className="text-xs text-[var(--text-secondary)]">{label}</span>
    </div>
  );
}

/**
 * Get resource summary from plan spec
 */
function getResourceSummary(plan: DeploymentPlan): {
  compute: number;
  database: number;
  storage: number;
} {
  const summary = { compute: 0, database: 0, storage: 0 };

  if (!plan.planSpec?.resources) {
    return summary;
  }

  for (const resource of plan.planSpec.resources) {
    const type = resource.type.toLowerCase();
    if (type.includes('ec2') || type.includes('lambda') || type.includes('ecs')) {
      summary.compute++;
    } else if (type.includes('rds') || type.includes('dynamodb') || type.includes('elasticache')) {
      summary.database++;
    } else if (type.includes('s3') || type.includes('ebs') || type.includes('efs')) {
      summary.storage++;
    }
  }

  return summary;
}

export default PlanCard;
