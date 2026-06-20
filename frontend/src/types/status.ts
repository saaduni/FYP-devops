/**
 * Canonical 7-state deployment status — the single vocabulary the frontend
 * renders from, mirroring `core.deployment_contracts.CanonicalStatus` on the
 * backend.
 *
 * Any legacy raw status (``deploying``, ``in_progress``, ``success``, etc.)
 * must pass through `normalizeStatus` before reaching any UI code. Card
 * badges, list filters, and banner color logic all branch on this union and
 * nothing else.
 */

export type CanonicalStatus =
  | 'pending'
  | 'running'
  | 'awaiting_approval'
  | 'succeeded'
  | 'partial'
  | 'failed'
  | 'rolled_back';

/** Narrower set: still-in-flight runs the UI should show with live indicators. */
export const ACTIVE_STATUSES: ReadonlySet<CanonicalStatus> = new Set([
  'pending',
  'running',
  'awaiting_approval',
]);

/** Terminal outcomes. */
export const TERMINAL_STATUSES: ReadonlySet<CanonicalStatus> = new Set([
  'succeeded',
  'partial',
  'failed',
  'rolled_back',
]);

const STATUS_ALIASES: Record<string, CanonicalStatus> = {
  // pending family
  pending: 'pending',
  queued: 'pending',
  created: 'pending',
  draft: 'pending',
  not_started: 'pending',
  // running family
  running: 'running',
  in_progress: 'running',
  starting: 'running',
  deploying: 'running',
  applying: 'running',
  building: 'running',
  provisioning: 'running',
  approved: 'running',
  rolling_back: 'running',
  // approval
  awaiting_approval: 'awaiting_approval',
  pending_approval: 'awaiting_approval',
  needs_approval: 'awaiting_approval',
  // success
  succeeded: 'succeeded',
  success: 'succeeded',
  completed: 'succeeded',
  complete: 'succeeded',
  deployed: 'succeeded',
  // partial
  partial: 'partial',
  partial_success: 'partial',
  partially_succeeded: 'partial',
  // failure (cancelled/rejected collapse here per the 7-state vocabulary)
  failed: 'failed',
  failure: 'failed',
  error: 'failed',
  rollback_failed: 'failed',
  rejected: 'failed',
  cancelled: 'failed',
  canceled: 'failed',
  timeout: 'failed',
  // rollback
  rolled_back: 'rolled_back',
  rollback: 'rolled_back',
  reverted: 'rolled_back',
};

/**
 * Collapse any raw status string (backend, legacy UI types, unknown
 * future values) to one of seven canonical states. Unknown inputs map to
 * `pending` rather than throwing — a bad value must never prevent the UI
 * from rendering a card.
 */
export function normalizeStatus(raw: unknown): CanonicalStatus {
  if (raw == null || raw === '') return 'pending';
  const key = String(raw).trim().toLowerCase();
  return STATUS_ALIASES[key] ?? 'pending';
}

export function isActiveStatus(raw: unknown): boolean {
  return ACTIVE_STATUSES.has(normalizeStatus(raw));
}

export function isTerminalStatus(raw: unknown): boolean {
  return TERMINAL_STATUSES.has(normalizeStatus(raw));
}

/**
 * Short, human-facing label for a canonical status. These strings are the
 * ones the spec calls out for consistency across surfaces — "Deploying",
 * "Ready", "Failed", "Awaiting approval", "Rolled back".
 */
export function statusLabel(status: CanonicalStatus): string {
  switch (status) {
    case 'pending':
      return 'Pending';
    case 'running':
      return 'Deploying';
    case 'awaiting_approval':
      return 'Awaiting approval';
    case 'succeeded':
      return 'Ready';
    case 'partial':
      return 'Partial';
    case 'failed':
      return 'Failed';
    case 'rolled_back':
      return 'Rolled back';
  }
}

/**
 * Badge color family for a canonical status. Cards, banners, and list
 * filters pass through this single function so color never drifts.
 *
 * `live` = the badge should pulse (in-flight runs only).
 */
export interface StatusBadgeStyle {
  variant: 'success' | 'error' | 'warning' | 'info' | 'neutral';
  live: boolean;
}

export function statusBadgeStyle(status: CanonicalStatus): StatusBadgeStyle {
  switch (status) {
    case 'pending':
      return { variant: 'neutral', live: true };
    case 'running':
      return { variant: 'info', live: true };
    case 'awaiting_approval':
      return { variant: 'warning', live: true };
    case 'succeeded':
      return { variant: 'success', live: false };
    case 'partial':
      return { variant: 'warning', live: false };
    case 'failed':
      return { variant: 'error', live: false };
    case 'rolled_back':
      return { variant: 'warning', live: false };
  }
}

// ---------------------------------------------------------------------------
// Health + availability enums (mirror backend schemas)
// ---------------------------------------------------------------------------

export type DeploymentHealth = 'healthy' | 'degraded' | 'unhealthy' | 'unknown';

export type MonitoringAvailability = 'available' | 'pending' | 'unavailable';

export type CostAvailability = 'available' | 'pending' | 'unavailable';

const HEALTH_VALUES: ReadonlySet<string> = new Set([
  'healthy',
  'degraded',
  'unhealthy',
  'unknown',
]);

const AVAILABILITY_VALUES: ReadonlySet<string> = new Set([
  'available',
  'pending',
  'unavailable',
]);

export function normalizeHealth(raw: unknown): DeploymentHealth {
  if (typeof raw === 'string' && HEALTH_VALUES.has(raw)) {
    return raw as DeploymentHealth;
  }
  return 'unknown';
}

export function normalizeMonitoringAvailability(
  raw: unknown,
): MonitoringAvailability {
  if (typeof raw === 'string' && AVAILABILITY_VALUES.has(raw)) {
    return raw as MonitoringAvailability;
  }
  return 'pending';
}

export function normalizeCostAvailability(raw: unknown): CostAvailability {
  if (typeof raw === 'string' && AVAILABILITY_VALUES.has(raw)) {
    return raw as CostAvailability;
  }
  return 'pending';
}
