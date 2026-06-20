/**
 * Deployment-truth resolver — the single function card/dashboard/app-detail
 * surfaces use to derive what to render. No component recomputes status
 * internally; they all pass through here.
 *
 * Priority order (matches the product spec and the backend assembler):
 *   1. An active run (pending/running/awaiting_approval) dominates the card
 *   2. Otherwise a failed latest deployment surfaces a failure badge even
 *      when an older successful deploy is still serving production.
 *   3. Otherwise the current production deployment drives the label.
 *   4. Otherwise the app has never deployed (empty state).
 */

import type {
  Application,
  ApplicationDeploymentSummary,
  CanonicalStatus,
  CostAvailability,
  DeploymentHealth,
  DeploymentSummary,
  MonitoringAvailability,
  MonitoringTarget,
  StatusBadgeStyle,
} from '@/types';
import { normalizeStatus, statusBadgeStyle, statusLabel } from '@/types';

export interface DisplayState {
  /** Preferred canonical status for the primary badge. */
  status: CanonicalStatus;
  /** Pre-computed badge colour + live indicator. */
  badge: StatusBadgeStyle;
  /** Short human label ("Deploying", "Ready", "Failed", ...). */
  label: string;

  /** Current production URL, if any. */
  productionUrl: string | null;
  /** ISO timestamp the user should see as "last deployed". */
  lastDeployedAt: string | null;

  /** True when there is something still in flight. */
  hasActiveDeployment: boolean;
  activeDeploymentCount: number;
  activeDeployment: DeploymentSummary | null;

  /** True when a recent run failed — surface a failure badge independently
   * of the production state. */
  hasFailureBadge: boolean;
  latestFailedDeployment: DeploymentSummary | null;

  /** Target for the app-card primary action. Null means "no runs to resume". */
  resumeDeploymentId: string | null;
  /**
   * Deep-link href for the primary action. When there's an active run we
   * link to its logs view; otherwise we go to the app detail page.
   */
  resumeHref: string;

  /** Authoritative when populated by the backend; heuristic fallback otherwise. */
  deploymentHealth: DeploymentHealth;
  monitoringStatus: MonitoringAvailability;
  costStatus: CostAvailability;
  monitoringTarget: MonitoringTarget | null;

  /** Whether the summary-derived state is in use (vs. legacy fallback). */
  source: 'summary' | 'fallback';

  /** True if the app has never had any deployment record. */
  isEmpty: boolean;
}

function appDetailHref(appId: string): string {
  return `/applications/${appId}`;
}

function deploymentHref(_appId: string, deploymentId: string): string {
  // The deployment detail page lives at the top-level
  // `@src/app/(app)/deployments/[deploymentId]/page.tsx`, NOT nested
  // under `/applications/:appId/...`. Building a nested href here was
  // the cause of the Resume button landing on a 404.
  return `/deployments/${deploymentId}`;
}

/**
 * Build a :class:`DisplayState` from the backend-provided canonical
 * summary. This is the happy path; all new code should land here.
 */
export function resolveFromSummary(
  summary: ApplicationDeploymentSummary,
): DisplayState {
  const status = normalizeStatus(summary.displayStatus);
  const resumeId = summary.resumeDeploymentId ?? null;
  const resumeHref = resumeId
    ? deploymentHref(summary.appId, resumeId)
    : appDetailHref(summary.appId);

  return {
    status,
    badge: statusBadgeStyle(status),
    label: statusLabel(status),
    productionUrl: summary.productionUrl ?? null,
    lastDeployedAt: summary.lastDeployedAt ?? null,
    hasActiveDeployment: summary.activeDeployment !== null,
    activeDeploymentCount: summary.activeDeploymentCount ?? 0,
    activeDeployment: summary.activeDeployment ?? null,
    hasFailureBadge: summary.latestFailedDeployment !== null,
    latestFailedDeployment: summary.latestFailedDeployment ?? null,
    resumeDeploymentId: resumeId,
    resumeHref,
    deploymentHealth: summary.deploymentHealth,
    monitoringStatus: summary.monitoringStatus,
    costStatus: summary.costStatus,
    monitoringTarget: summary.monitoringTarget ?? null,
    source: 'summary',
    isEmpty: summary.totalDeployments === 0,
  };
}

/**
 * Legacy fallback for applications whose API payload did not include a
 * `deploymentSummary`. We derive the best we can from `environments[]` so
 * the card still renders, but we mark `source: 'fallback'` so pages that
 * care can show a degraded badge.
 */
export function resolveFromApplication(application: Application): DisplayState {
  const envs = application.environments ?? [];
  const envStatuses = envs.map((e) => e.status);
  const deploying = envStatuses.includes('deploying');
  const failed = envStatuses.includes('failed');
  const active = envStatuses.includes('active');

  let status: CanonicalStatus;
  if (deploying) status = 'running';
  else if (failed) status = 'failed';
  else if (active) status = 'succeeded';
  else status = 'pending';

  return {
    status,
    badge: statusBadgeStyle(status),
    label: statusLabel(status),
    productionUrl: null,
    lastDeployedAt: application.updatedAt ?? null,
    hasActiveDeployment: deploying,
    activeDeploymentCount: deploying ? 1 : 0,
    activeDeployment: null,
    hasFailureBadge: failed,
    latestFailedDeployment: null,
    resumeDeploymentId: null,
    resumeHref: appDetailHref(application.appId),
    deploymentHealth: active ? 'healthy' : failed ? 'unhealthy' : 'unknown',
    monitoringStatus: active ? 'available' : 'pending',
    costStatus: active ? 'available' : 'pending',
    monitoringTarget: null,
    source: 'fallback',
    isEmpty: envs.length === 0,
  };
}

/**
 * Entry point used by every card and header. Prefers the canonical
 * backend-supplied summary; falls back silently when the payload is from
 * a legacy endpoint.
 */
export function resolveDeploymentDisplay(
  application: Application,
): DisplayState {
  if (application.deploymentSummary) {
    return resolveFromSummary(application.deploymentSummary);
  }
  return resolveFromApplication(application);
}
