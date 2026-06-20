import { notFound } from 'next/navigation';
import { getPlan } from '@/lib/data/deployments';
import { getApplication } from '@/lib/data/applications';
import { Badge } from '@/components/ui/badge';
import { PlanSummary } from '@/components/plans/PlanSummary';
import { CostEstimate } from '@/components/plans/CostEstimate';
import { ResourceSection } from '@/components/plans/ResourceSection';
import { DiffViewer } from '@/components/plans/DiffViewer';
import { PlanActions } from '@/components/plans/PlanActions';
import { ArrowLeft, FileText } from 'lucide-react';
import Link from 'next/link';
import type { PlanStatus } from '@/types';

interface PlanReviewPageProps {
  params: Promise<{ planId: string }>;
}

/**
 * Get badge variant based on plan status
 */
function getStatusBadgeVariant(status: PlanStatus): 'success' | 'warning' | 'error' | 'info' | 'neutral' {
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
 * Plan Review Page - Server Component
 * Displays deployment plan details with two-column layout
 * Requirements: 6.1
 */
export default async function PlanReviewPage({ params }: PlanReviewPageProps) {
  const { planId } = await params;
  
  let plan;
  let application;
  
  try {
    plan = await getPlan(planId);
    application = await getApplication(plan.appId);
  } catch (error) {
    notFound();
  }

  // Find the target environment
  const targetEnvironment = application.environments.find(
    (env) => env.envId === plan.envId
  );

  // Group resources by type for display
  const resourcesByType = plan.planSpec.resources.reduce((acc, resource) => {
    const type = resource.type;
    if (!acc[type]) {
      acc[type] = [];
    }
    acc[type].push(resource);
    return acc;
  }, {} as Record<string, typeof plan.planSpec.resources>);

  return (
    <div className="min-h-screen">
      {/* Header */}
      <div className="border-b border-[var(--border-default)] bg-[var(--background-secondary)]">
        <div className="max-w-7xl mx-auto px-6 py-4">
          {/* Back link */}
          <Link
            href="/chat"
            className="inline-flex items-center gap-2 text-sm text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors mb-4"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Chat
          </Link>

          {/* Title and status */}
          <div className="flex items-start justify-between">
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 rounded-lg bg-[var(--background-tertiary)] flex items-center justify-center">
                <FileText className="h-6 w-6 text-[var(--text-secondary)]" />
              </div>
              <div>
                <h1 className="text-2xl font-semibold text-[var(--text-primary)]">
                  Deployment Plan
                </h1>
                <p className="text-sm text-[var(--text-secondary)] mt-1">
                  {application.name} → {targetEnvironment?.name || plan.envId}
                </p>
              </div>
            </div>
            <Badge 
              variant={getStatusBadgeVariant(plan.status)} 
              dot={plan.status === 'ready_for_approval'}
            >
              {getStatusLabel(plan.status)}
            </Badge>
          </div>
        </div>
      </div>

      {/* Main content - Two column layout */}
      <div className="max-w-7xl mx-auto px-6 py-8">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
          {/* Left column - Summary */}
          <div className="lg:col-span-1 space-y-6">
            <PlanSummary
              plan={plan}
              applicationName={application.name}
              environmentName={targetEnvironment?.name || plan.envId}
            />
            
            <CostEstimate
              costEstimateUsd={plan.costEstimateUsd}
              costBreakdown={plan.costBreakdown}
              tierCheckStatus={plan.tierCheckStatus}
            />

            {/* Warnings */}
            {plan.warnings.length > 0 && (
              <div className="rounded-lg border border-[var(--status-warning)]/20 bg-[var(--status-warning)]/5 p-4">
                <h3 className="text-sm font-medium text-[var(--status-warning)] mb-2">
                  Warnings
                </h3>
                <ul className="space-y-2">
                  {plan.warnings.map((warning, index) => (
                    <li
                      key={index}
                      className="text-sm text-[var(--text-secondary)] flex items-start gap-2"
                    >
                      <span className="text-[var(--status-warning)]">•</span>
                      {warning}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Actions */}
            <PlanActions
              planId={plan.planId}
              status={plan.status}
              sessionId={plan.sessionId}
            />
          </div>

          {/* Right column - Details */}
          <div className="lg:col-span-2 space-y-6">
            {/* Resource Sections */}
            {Object.entries(resourcesByType).map(([type, resources]) => (
              <ResourceSection
                key={type}
                title={type}
                resources={resources}
              />
            ))}

            {/* Changes Summary */}
            {plan.planSpec.changes.length > 0 && (
              <div className="rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] p-4">
                <h3 className="text-sm font-medium text-[var(--text-primary)] mb-4">
                  Planned Changes
                </h3>
                <div className="space-y-2">
                  {plan.planSpec.changes.map((change, index) => (
                    <div
                      key={index}
                      className="flex items-center gap-3 text-sm"
                    >
                      <span
                        className={`px-2 py-0.5 rounded text-xs font-medium ${
                          change.action === 'create'
                            ? 'bg-[var(--status-success)]/10 text-[var(--status-success)]'
                            : change.action === 'update'
                            ? 'bg-[var(--status-info)]/10 text-[var(--status-info)]'
                            : 'bg-[var(--status-error)]/10 text-[var(--status-error)]'
                        }`}
                      >
                        {change.action}
                      </span>
                      <span className="text-[var(--text-secondary)]">
                        {change.resourceType}
                      </span>
                      <span className="text-[var(--text-primary)]">
                        {change.resourceName}
                      </span>
                      <span className="text-[var(--text-tertiary)] text-xs">
                        {change.details}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Diff Viewer - DevOps/Admin only */}
            <DiffViewer planId={plan.planId} />
          </div>
        </div>
      </div>
    </div>
  );
}
