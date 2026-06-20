'use client';

import * as React from 'react';
import Link from 'next/link';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Activity, ArrowRight, AlertTriangle, DollarSign } from 'lucide-react';
import type { DisplayState } from '@/lib/deployment-truth';
import { statusLabel } from '@/types';
import { ApprovalActionButtons } from './ApprovalActionButtons';

/**
 * Pure props-based banner the user sees any time they have unfinished
 * work to resume: an active deployment still running, or a freshly-failed
 * run that requires action.
 *
 * The banner is deliberately stateless — it takes a {@link DisplayState}
 * from the truth resolver so the same component can be used on:
 *
 *   - app card (inline, small)
 *   - app detail page (full-width header)
 *   - dashboard (list of apps with work to resume)
 *   - deployments list page
 *
 * Rendering rules:
 *   - `hasActiveDeployment` → accent blue banner, "Resume" CTA
 *   - no active but `hasFailureBadge` → red banner, "View failure" CTA
 *   - otherwise → renders nothing (null)
 */
export interface DeploymentResumeBannerProps {
  display: DisplayState;
  /** Full application name for the banner header. */
  appName?: string;
  /** Visual density. ``compact`` is used inside cards; ``full`` on dedicated pages. */
  density?: 'compact' | 'full';
}

export function DeploymentResumeBanner({
  display,
  appName,
  density = 'full',
}: DeploymentResumeBannerProps) {
  // Approval-pending must be checked BEFORE the generic active branch
  // because awaiting_approval is also classified as active. We want the
  // amber gate banner with inline approve/reject buttons rather than the
  // blue "Resume" CTA — the user shouldn't have to click through to a
  // deployment page just to act on a cost-threshold decision.
  const awaitingApproval =
    display.status === 'awaiting_approval' &&
    display.activeDeployment?.deploymentId;
  if (awaitingApproval) {
    const deploymentId = display.activeDeployment!.deploymentId;
    return (
      <ApprovalBannerShell
        density={density}
        title={
          appName
            ? `${appName} is waiting for cost approval`
            : 'Deployment is waiting for cost approval'
        }
        subtitle={
          display.activeDeployment?.currentStep ||
          'Estimated monthly cost exceeds your threshold. Approve to resume the pipeline, or reject to cancel.'
        }
        deploymentId={deploymentId}
      />
    );
  }

  if (display.hasActiveDeployment) {
    return (
      <ResumeBannerShell
        tone="active"
        density={density}
        icon={<Activity className="h-4 w-4 animate-pulse" />}
        title={
          display.activeDeploymentCount > 1
            ? `${display.activeDeploymentCount} deployments in progress`
            : appName
              ? `Deployment in progress for ${appName}`
              : 'Deployment in progress'
        }
        subtitle={`${statusLabel(display.status)}${
          display.activeDeployment?.currentStep
            ? ` — ${display.activeDeployment.currentStep}`
            : ''
        }`}
        href={display.resumeHref}
        cta="Resume"
      />
    );
  }

  if (display.hasFailureBadge && !display.isEmpty) {
    return (
      <ResumeBannerShell
        tone="failure"
        density={density}
        icon={<AlertTriangle className="h-4 w-4" />}
        title={
          appName
            ? `Last deployment of ${appName} failed`
            : 'Last deployment failed'
        }
        subtitle={
          display.latestFailedDeployment?.errorDetails ||
          'Open the failure to see the logs and retry.'
        }
        href={display.resumeHref}
        cta="View failure"
      />
    );
  }

  return null;
}

DeploymentResumeBanner.displayName = 'DeploymentResumeBanner';

interface ShellProps {
  tone: 'active' | 'failure';
  density: 'compact' | 'full';
  icon: React.ReactNode;
  title: string;
  subtitle?: string;
  href: string;
  cta: string;
}

interface ApprovalShellProps {
  density: 'compact' | 'full';
  title: string;
  subtitle?: string;
  deploymentId: string;
}

function ApprovalBannerShell({
  density,
  title,
  subtitle,
  deploymentId,
}: ApprovalShellProps) {
  const pad = density === 'compact' ? 'none' : 'md';
  return (
    <Card
      padding={pad}
      className={`border-[var(--status-warning)]/30 bg-[var(--status-warning-bg)] ${
        density === 'compact' ? 'px-3 py-2' : 'px-4 py-3'
      }`}
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="flex items-start gap-3 flex-1 min-w-0">
          <div className="h-8 w-8 rounded-full bg-[var(--status-warning)]/15 flex items-center justify-center flex-shrink-0">
            <DollarSign className="h-4 w-4 text-[var(--status-warning)]" />
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium text-[var(--text-primary)]">
              {title}
            </p>
            {subtitle && (
              <p className="text-xs text-[var(--text-secondary)] mt-0.5">
                {subtitle}
              </p>
            )}
          </div>
        </div>
        <ApprovalActionButtons
          deploymentId={deploymentId}
          size="sm"
          className="sm:flex-shrink-0"
        />
      </div>
    </Card>
  );
}

function ResumeBannerShell({
  tone,
  density,
  icon,
  title,
  subtitle,
  href,
  cta,
}: ShellProps) {
  const pad = density === 'compact' ? 'none' : 'md';
  const cls =
    tone === 'active'
      ? 'border-[var(--accent-blue)]/30 bg-[var(--accent-blue)]/5'
      : 'border-[var(--status-error)]/30 bg-[var(--status-error)]/5';
  const iconCls =
    tone === 'active'
      ? 'text-[var(--accent-blue)]'
      : 'text-[var(--status-error)]';

  return (
    <Card padding={pad} className={`${cls} ${density === 'compact' ? 'px-3 py-2' : 'px-4 py-3'}`}>
      <div className="flex items-center gap-3">
        <div className={`flex-shrink-0 ${iconCls}`}>{icon}</div>
        <div className="flex-1 min-w-0">
          <p className="text-sm font-medium text-[var(--text-primary)] truncate">
            {title}
          </p>
          {subtitle && (
            <p className="text-xs text-[var(--text-secondary)] truncate">
              {subtitle}
            </p>
          )}
        </div>
        <Button asChild variant={tone === 'active' ? 'primary' : 'secondary'} size="sm">
          <Link href={href}>
            {cta}
            <ArrowRight className="h-3 w-3 ml-1" />
          </Link>
        </Button>
      </div>
    </Card>
  );
}
