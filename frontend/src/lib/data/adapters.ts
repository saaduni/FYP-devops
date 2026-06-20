/**
 * Payload adapters.
 *
 * The backend already emits the canonical camelCase shapes, but in
 * practice the frontend still sees legacy fields from older records and
 * from downstream routes that haven't been migrated yet. These adapters
 * are the single normalization layer — UI code never reaches into a raw
 * record's `snake_case` keys or string-array `logs` shape.
 */

import type {
  ApplicationDeploymentSummary,
  CanonicalDeploymentLogEntry,
  CanonicalDeploymentLogsResponse,
  DeploymentSummary,
  DeploymentTimeline,
  MonitoringTarget,
  TimelineEvent,
} from '@/types';
import {
  normalizeCostAvailability,
  normalizeHealth,
  normalizeMonitoringAvailability,
  normalizeStatus,
} from '@/types';

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------

type AnyRecord = Record<string, unknown>;

function pick<T = unknown>(raw: AnyRecord, ...keys: string[]): T | undefined {
  for (const k of keys) {
    const v = raw[k];
    if (v !== undefined && v !== null && v !== '') {
      return v as T;
    }
  }
  return undefined;
}

function asString(v: unknown, fallback = ''): string {
  if (v == null) return fallback;
  if (typeof v === 'string') return v;
  return String(v);
}

function asOptionalString(v: unknown): string | null {
  if (v == null) return null;
  const s = String(v);
  return s === '' ? null : s;
}

function asInt(v: unknown, fallback = 0): number {
  if (typeof v === 'number' && Number.isFinite(v)) return Math.trunc(v);
  if (typeof v === 'string') {
    const n = parseInt(v, 10);
    if (!Number.isNaN(n)) return n;
  }
  return fallback;
}

function asBool(v: unknown, fallback = false): boolean {
  if (typeof v === 'boolean') return v;
  if (v === 'true' || v === 1) return true;
  if (v === 'false' || v === 0) return false;
  return fallback;
}

function asRecordArray(v: unknown): AnyRecord[] {
  if (!Array.isArray(v)) return [];
  return v.filter((x): x is AnyRecord => typeof x === 'object' && x !== null);
}

// ---------------------------------------------------------------------------
// DeploymentSummary
// ---------------------------------------------------------------------------

export function adaptDeploymentSummary(raw: unknown): DeploymentSummary {
  const r = (raw ?? {}) as AnyRecord;
  const rawStatus = asOptionalString(pick(r, 'status', 'rawStatus'));
  return {
    deploymentId: asString(pick(r, 'deploymentId', 'deployment_id', 'id')),
    appId: asString(pick(r, 'appId', 'app_id')),
    userId: asString(pick(r, 'userId', 'user_id', 'triggeredByUserId')),
    status: normalizeStatus(pick(r, 'status', 'canonicalStatus', 'rawStatus')),
    rawStatus,
    progress: asInt(r.progress, 0),
    currentStep: asOptionalString(pick(r, 'currentStep', 'current_step')),
    url: asOptionalString(r.url),
    deploymentMode: asOptionalString(pick(r, 'deploymentMode', 'deployment_mode')),
    isProduction: asBool(pick(r, 'isProduction', 'is_production')),
    isActive: asBool(pick(r, 'isActive', 'is_active')),
    isRollback: asBool(pick(r, 'isRollback', 'is_rollback')),
    version: typeof r.version === 'number' ? r.version : null,
    commitSha: asOptionalString(pick(r, 'commitSha', 'commit_sha')),
    commitMessage: asOptionalString(pick(r, 'commitMessage', 'commit_message')),
    branch: asOptionalString(r.branch),
    trigger: asOptionalString(r.trigger),
    createdAt: asOptionalString(pick(r, 'createdAt', 'created_at', 'startTime')),
    updatedAt: asOptionalString(pick(r, 'updatedAt', 'updated_at')),
    completedAt: asOptionalString(
      pick(r, 'completedAt', 'completed_at', 'endTime', 'failed_at', 'failedAt'),
    ),
    errorDetails: asOptionalString(
      pick(r, 'errorDetails', 'error_details', 'error'),
    ),
  };
}

// ---------------------------------------------------------------------------
// MonitoringTarget
// ---------------------------------------------------------------------------

export function adaptMonitoringTarget(raw: unknown): MonitoringTarget | null {
  if (!raw || typeof raw !== 'object') return null;
  const r = raw as AnyRecord;
  const deploymentId = asString(pick(r, 'deploymentId', 'deployment_id'));
  const appId = asString(pick(r, 'appId', 'app_id'));
  if (!deploymentId && !appId) return null;
  const hints = (r.resourceHints ?? r.resource_hints) as AnyRecord | undefined;
  return {
    kind: 'deployment',
    deploymentId,
    appId,
    region: asString(pick(r, 'region', 'awsRegion', 'aws_region'), 'us-east-1'),
    resourceHints: hints && typeof hints === 'object' ? hints : {},
  };
}

// ---------------------------------------------------------------------------
// ApplicationDeploymentSummary
// ---------------------------------------------------------------------------

function adaptOptionalSummary(raw: unknown): DeploymentSummary | null {
  if (raw == null) return null;
  return adaptDeploymentSummary(raw);
}

export function adaptApplicationDeploymentSummary(
  raw: unknown,
): ApplicationDeploymentSummary | null {
  if (!raw || typeof raw !== 'object') return null;
  const r = raw as AnyRecord;
  const appId = asString(pick(r, 'appId', 'app_id'));
  if (!appId) return null;

  return {
    appId,
    activeDeployment: adaptOptionalSummary(
      pick(r, 'activeDeployment', 'active_deployment'),
    ),
    activeDeploymentCount: asInt(
      pick(r, 'activeDeploymentCount', 'active_deployment_count'),
      0,
    ),
    latestDeployment: adaptOptionalSummary(
      pick(r, 'latestDeployment', 'latest_deployment'),
    ),
    currentProductionDeployment: adaptOptionalSummary(
      pick(r, 'currentProductionDeployment', 'current_production_deployment'),
    ),
    latestFailedDeployment: adaptOptionalSummary(
      pick(r, 'latestFailedDeployment', 'latest_failed_deployment'),
    ),
    resumeDeploymentId: asOptionalString(
      pick(r, 'resumeDeploymentId', 'resume_deployment_id'),
    ),
    productionUrl: asOptionalString(
      pick(r, 'productionUrl', 'production_url'),
    ),
    deploymentHealth: normalizeHealth(
      pick(r, 'deploymentHealth', 'deployment_health'),
    ),
    monitoringStatus: normalizeMonitoringAvailability(
      pick(r, 'monitoringStatus', 'monitoring_status'),
    ),
    costStatus: normalizeCostAvailability(pick(r, 'costStatus', 'cost_status')),
    monitoringTarget: adaptMonitoringTarget(
      pick(r, 'monitoringTarget', 'monitoring_target'),
    ),
    displayStatus: normalizeStatus(pick(r, 'displayStatus', 'display_status')),
    lastDeployedAt: asOptionalString(
      pick(r, 'lastDeployedAt', 'last_deployed_at'),
    ),
    totalDeployments: asInt(
      pick(r, 'totalDeployments', 'total_deployments'),
      0,
    ),
  };
}

// ---------------------------------------------------------------------------
// DeploymentTimeline
// ---------------------------------------------------------------------------

function adaptTimelineEvent(raw: unknown): TimelineEvent {
  const r = (raw ?? {}) as AnyRecord;
  return {
    stage: asString(r.stage),
    message: asString(r.message),
    status: normalizeStatus(r.status),
    timestamp: asOptionalString(r.timestamp),
    componentId: asOptionalString(pick(r, 'componentId', 'component_id')),
    level: asString(r.level, 'info'),
  };
}

export function adaptDeploymentTimeline(raw: unknown): DeploymentTimeline | null {
  if (!raw || typeof raw !== 'object') return null;
  const r = raw as AnyRecord;
  const deploymentId = asString(pick(r, 'deploymentId', 'deployment_id'));
  if (!deploymentId) return null;

  const events = Array.isArray(r.events)
    ? (r.events as unknown[]).map(adaptTimelineEvent)
    : [];

  return {
    deploymentId,
    appId: asString(pick(r, 'appId', 'app_id')),
    status: normalizeStatus(r.status),
    progress: asInt(r.progress, 0),
    currentStep: asOptionalString(pick(r, 'currentStep', 'current_step')),
    events,
    componentRuns: asRecordArray(pick(r, 'componentRuns', 'component_runs')),
    frontendUrl: asOptionalString(pick(r, 'frontendUrl', 'frontend_url')),
    backendUrl: asOptionalString(pick(r, 'backendUrl', 'backend_url')),
    url: asOptionalString(r.url),
    health: normalizeHealth(r.health),
    monitoringTarget: adaptMonitoringTarget(
      pick(r, 'monitoringTarget', 'monitoring_target'),
    ),
    monitoringStatus: normalizeMonitoringAvailability(
      pick(r, 'monitoringStatus', 'monitoring_status'),
    ),
    costStatus: normalizeCostAvailability(pick(r, 'costStatus', 'cost_status')),
    isFinalized: asBool(pick(r, 'isFinalized', 'is_finalized')),
    startedAt: asOptionalString(pick(r, 'startedAt', 'started_at')),
    completedAt: asOptionalString(pick(r, 'completedAt', 'completed_at')),
    errorDetails: asOptionalString(
      pick(r, 'errorDetails', 'error_details', 'error'),
    ),
  };
}

// ---------------------------------------------------------------------------
// Logs
// ---------------------------------------------------------------------------

function adaptLogEntry(
  raw: unknown,
  deploymentIdFallback: string,
): CanonicalDeploymentLogEntry {
  const r = (raw ?? {}) as AnyRecord;
  return {
    id: asString(pick(r, 'id', 'log_id')),
    deploymentId: asString(
      pick(r, 'deploymentId', 'deployment_id'),
      deploymentIdFallback,
    ),
    timestamp: asString(r.timestamp),
    stage: asString(r.stage),
    level: asString(r.level, 'info'),
    message: asString(r.message),
    componentId: asOptionalString(pick(r, 'componentId', 'component_id')),
  };
}

/**
 * Adapt any logs payload — canonical, legacy snake-cased, or even a raw
 * string array from the oldest call sites — into the single canonical
 * shape used by inline and full-screen log views.
 */
export function adaptDeploymentLogsResponse(
  raw: unknown,
  deploymentIdFallback = '',
): CanonicalDeploymentLogsResponse {
  // Legacy shape #1: just a string[]
  if (Array.isArray(raw) && raw.every((x) => typeof x === 'string')) {
    const logs: CanonicalDeploymentLogEntry[] = (raw as string[]).map(
      (msg, idx) => ({
        id: `line-${idx}`,
        deploymentId: deploymentIdFallback,
        timestamp: '',
        stage: '',
        level: 'info',
        message: msg,
      }),
    );
    return {
      deploymentId: deploymentIdFallback,
      componentId: null,
      stage: null,
      logs,
      count: logs.length,
      nextToken: null,
    };
  }

  // Legacy shape #2: { logs: DeploymentLog[] } where entries are snake-cased
  // Legacy shape #3: the canonical shape
  const r = (raw && typeof raw === 'object' ? raw : {}) as AnyRecord;
  const deploymentId = asString(
    pick(r, 'deploymentId', 'deployment_id'),
    deploymentIdFallback,
  );
  const rawLogs = Array.isArray(r.logs) ? (r.logs as unknown[]) : [];
  const logs = rawLogs.map((entry) => adaptLogEntry(entry, deploymentId));

  return {
    deploymentId,
    componentId: asOptionalString(pick(r, 'componentId', 'component_id')),
    stage: asOptionalString(r.stage),
    logs,
    count: asInt(r.count, logs.length),
    nextToken: asOptionalString(pick(r, 'nextToken', 'next_token')),
  };
}
