/**
 * Canonical deployment contract types consumed by the frontend.
 *
 * These shapes mirror the backend's `core.deployment_contracts` package
 * after adapter normalization. The backend emits camelCase on the wire;
 * all `snake_case` legacy aliases are collapsed in
 * `@/lib/data/adapters` before reaching UI code.
 */

import type {
  CanonicalStatus,
  CostAvailability,
  DeploymentHealth,
  MonitoringAvailability,
} from './status';

/** Compact deployment row (used inside summaries and dashboard lists). */
export interface DeploymentSummary {
  deploymentId: string;
  appId: string;
  userId: string;
  status: CanonicalStatus;
  /** The exact server-side raw value, preserved for debugging / tooltips. */
  rawStatus?: string | null;
  progress: number;
  currentStep?: string | null;
  url?: string | null;
  deploymentMode?: string | null;
  isProduction: boolean;
  isActive: boolean;
  isRollback: boolean;
  version?: number | null;
  commitSha?: string | null;
  commitMessage?: string | null;
  branch?: string | null;
  trigger?: string | null;
  createdAt?: string | null;
  updatedAt?: string | null;
  completedAt?: string | null;
  errorDetails?: string | null;
}

/** Stable identifier the monitoring tab passes to the metrics API. */
export interface MonitoringTarget {
  kind: 'deployment';
  deploymentId: string;
  appId: string;
  region: string;
  resourceHints: Record<string, unknown>;
}

/**
 * Per-application deployment truth — the single object that drives app
 * cards, the dashboard applications overview, and the app detail header.
 *
 * Invariants:
 *   - `activeDeployment` is the run the user should resume first when
 *     they land on the app.
 *   - `currentProductionDeployment` is the one serving traffic; null
 *     means "no production yet".
 *   - `latestFailedDeployment` can co-exist with a successful production
 *     — the card must surface BOTH.
 *   - `displayStatus` is the pre-computed rollup for the main card badge
 *     (active > failure > production). Use this instead of deriving one
 *     locally.
 */
export interface ApplicationDeploymentSummary {
  appId: string;
  activeDeployment: DeploymentSummary | null;
  activeDeploymentCount: number;
  latestDeployment: DeploymentSummary | null;
  currentProductionDeployment: DeploymentSummary | null;
  latestFailedDeployment: DeploymentSummary | null;
  resumeDeploymentId: string | null;
  productionUrl: string | null;
  deploymentHealth: DeploymentHealth;
  monitoringStatus: MonitoringAvailability;
  costStatus: CostAvailability;
  monitoringTarget: MonitoringTarget | null;
  displayStatus: CanonicalStatus;
  lastDeployedAt: string | null;
  totalDeployments: number;
}

// ---------------------------------------------------------------------------
// Timeline
// ---------------------------------------------------------------------------

export interface TimelineEvent {
  stage: string;
  message: string;
  status: CanonicalStatus;
  timestamp: string | null;
  componentId?: string | null;
  level: string;
}

export interface DeploymentTimeline {
  deploymentId: string;
  appId: string;
  status: CanonicalStatus;
  progress: number;
  currentStep: string | null;
  events: TimelineEvent[];
  componentRuns: Record<string, unknown>[];
  frontendUrl: string | null;
  backendUrl: string | null;
  url: string | null;
  health: DeploymentHealth;
  monitoringTarget: MonitoringTarget | null;
  monitoringStatus: MonitoringAvailability;
  costStatus: CostAvailability;
  isFinalized: boolean;
  startedAt: string | null;
  completedAt: string | null;
  errorDetails: string | null;
}

// ---------------------------------------------------------------------------
// Canonical logs
// ---------------------------------------------------------------------------

export interface CanonicalDeploymentLogEntry {
  id: string;
  deploymentId: string;
  timestamp: string;
  stage: string;
  level: string;
  message: string;
  componentId?: string | null;
}

/**
 * The canonical logs response — ascending timestamp order so streaming
 * consumers can append without re-sorting.
 */
export interface CanonicalDeploymentLogsResponse {
  deploymentId: string;
  componentId?: string | null;
  stage?: string | null;
  logs: CanonicalDeploymentLogEntry[];
  count: number;
  nextToken?: string | null;
}
