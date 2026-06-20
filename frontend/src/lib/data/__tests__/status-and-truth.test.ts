/**
 * Unit tests for the F1 trust surface:
 *
 *   - Status vocabulary normalization + badge styling
 *   - Canonical payload adapters (summary, timeline, logs)
 *   - Deployment-truth resolver used by app cards and the app detail page
 *
 * These are pure functions; no React, no DOM. Playwright covers render
 * behaviour in F2.
 */

import { describe, expect, it } from 'vitest';

import {
  isActiveStatus,
  isTerminalStatus,
  normalizeCostAvailability,
  normalizeHealth,
  normalizeMonitoringAvailability,
  normalizeStatus,
  statusBadgeStyle,
  statusLabel,
  type CanonicalStatus,
} from '@/types';
import {
  adaptApplicationDeploymentSummary,
  adaptDeploymentLogsResponse,
  adaptDeploymentSummary,
  adaptDeploymentTimeline,
  adaptMonitoringTarget,
} from '@/lib/data/adapters';
import {
  resolveDeploymentDisplay,
  resolveFromApplication,
  resolveFromSummary,
} from '@/lib/data/deployment-truth';
import type {
  Application,
  ApplicationDeploymentSummary,
  DeploymentSummary,
} from '@/types';

// ---------------------------------------------------------------------------
// Status vocabulary
// ---------------------------------------------------------------------------

describe('normalizeStatus', () => {
  it.each<[string, CanonicalStatus]>([
    ['pending', 'pending'],
    ['queued', 'pending'],
    ['draft', 'pending'],
    ['running', 'running'],
    ['deploying', 'running'],
    ['in_progress', 'running'],
    ['applying', 'running'],
    ['starting', 'running'],
    ['approved', 'running'],
    ['rolling_back', 'running'],
    ['pending_approval', 'awaiting_approval'],
    ['awaiting_approval', 'awaiting_approval'],
    ['success', 'succeeded'],
    ['succeeded', 'succeeded'],
    ['completed', 'succeeded'],
    ['deployed', 'succeeded'],
    ['failed', 'failed'],
    ['rejected', 'failed'],
    ['cancelled', 'failed'],
    ['canceled', 'failed'],
    ['rollback_failed', 'failed'],
    ['timeout', 'failed'],
    ['partial', 'partial'],
    ['rolled_back', 'rolled_back'],
    ['rollback', 'rolled_back'],
  ])('maps %s -> %s', (input, expected) => {
    expect(normalizeStatus(input)).toBe(expected);
  });

  it('handles case-insensitive input', () => {
    expect(normalizeStatus('SUCCEEDED')).toBe('succeeded');
    expect(normalizeStatus('Running')).toBe('running');
  });

  it('collapses unknown values to pending rather than throwing', () => {
    expect(normalizeStatus('wat')).toBe('pending');
    expect(normalizeStatus(null)).toBe('pending');
    expect(normalizeStatus(undefined)).toBe('pending');
    expect(normalizeStatus('')).toBe('pending');
    expect(normalizeStatus(42)).toBe('pending');
  });

  it('classifies active and terminal correctly', () => {
    expect(isActiveStatus('deploying')).toBe(true);
    expect(isActiveStatus('pending_approval')).toBe(true);
    expect(isActiveStatus('succeeded')).toBe(false);
    expect(isTerminalStatus('succeeded')).toBe(true);
    expect(isTerminalStatus('rolled_back')).toBe(true);
    expect(isTerminalStatus('running')).toBe(false);
  });

  it('labels match the product vocabulary', () => {
    expect(statusLabel('running')).toBe('Deploying');
    expect(statusLabel('succeeded')).toBe('Ready');
    expect(statusLabel('awaiting_approval')).toBe('Awaiting approval');
    expect(statusLabel('failed')).toBe('Failed');
    expect(statusLabel('rolled_back')).toBe('Rolled back');
    expect(statusLabel('partial')).toBe('Partial');
  });

  it('marks active statuses as live so badges pulse', () => {
    expect(statusBadgeStyle('running').live).toBe(true);
    expect(statusBadgeStyle('awaiting_approval').live).toBe(true);
    expect(statusBadgeStyle('succeeded').live).toBe(false);
    expect(statusBadgeStyle('failed').live).toBe(false);
  });

  it('normalizes health/monitoring/cost tolerantly', () => {
    expect(normalizeHealth('healthy')).toBe('healthy');
    expect(normalizeHealth('wat')).toBe('unknown');
    expect(normalizeMonitoringAvailability('available')).toBe('available');
    expect(normalizeMonitoringAvailability('on-fire')).toBe('pending');
    expect(normalizeCostAvailability('unavailable')).toBe('unavailable');
    expect(normalizeCostAvailability(null)).toBe('pending');
  });
});

// ---------------------------------------------------------------------------
// Adapters — tolerance to snake_case / legacy payloads
// ---------------------------------------------------------------------------

describe('adaptDeploymentSummary', () => {
  it('accepts canonical camelCase', () => {
    const s = adaptDeploymentSummary({
      deploymentId: 'd1',
      appId: 'a1',
      userId: 'u1',
      status: 'succeeded',
      url: 'https://x.example',
      progress: 100,
      createdAt: '2024-01-01T00:00:00',
    });
    expect(s.deploymentId).toBe('d1');
    expect(s.status).toBe('succeeded');
    expect(s.url).toBe('https://x.example');
    expect(s.progress).toBe(100);
  });

  it('falls back to snake_case keys', () => {
    const s = adaptDeploymentSummary({
      deployment_id: 'd1',
      app_id: 'a1',
      user_id: 'u1',
      status: 'deploying',
      current_step: 'building',
      created_at: '2024-01-01T00:00:00',
      error_details: 'boom',
    });
    expect(s.deploymentId).toBe('d1');
    expect(s.appId).toBe('a1');
    expect(s.userId).toBe('u1');
    expect(s.status).toBe('running');
    expect(s.currentStep).toBe('building');
    expect(s.createdAt).toBe('2024-01-01T00:00:00');
    expect(s.errorDetails).toBe('boom');
  });

  it('returns a safe object for malformed input', () => {
    const s = adaptDeploymentSummary(null);
    expect(s.deploymentId).toBe('');
    expect(s.status).toBe('pending');
    expect(s.progress).toBe(0);
  });
});

describe('adaptApplicationDeploymentSummary', () => {
  it('parses a full canonical payload', () => {
    const summary = adaptApplicationDeploymentSummary({
      appId: 'a1',
      activeDeployment: null,
      activeDeploymentCount: 0,
      latestDeployment: {
        deploymentId: 'd1',
        appId: 'a1',
        userId: 'u1',
        status: 'succeeded',
        url: 'https://prod.example',
      },
      currentProductionDeployment: {
        deploymentId: 'd1',
        appId: 'a1',
        userId: 'u1',
        status: 'succeeded',
        url: 'https://prod.example',
      },
      latestFailedDeployment: null,
      resumeDeploymentId: 'd1',
      productionUrl: 'https://prod.example',
      deploymentHealth: 'healthy',
      monitoringStatus: 'available',
      costStatus: 'pending',
      monitoringTarget: {
        kind: 'deployment',
        deploymentId: 'd1',
        appId: 'a1',
        region: 'us-east-1',
        resourceHints: { ecs_cluster: 'x' },
      },
      displayStatus: 'succeeded',
      lastDeployedAt: '2024-01-01T00:00:00',
      totalDeployments: 1,
    });
    expect(summary).not.toBeNull();
    expect(summary!.productionUrl).toBe('https://prod.example');
    expect(summary!.monitoringStatus).toBe('available');
    expect(summary!.costStatus).toBe('pending');
    expect(summary!.monitoringTarget?.resourceHints).toEqual({
      ecs_cluster: 'x',
    });
  });

  it('rejects a payload with no appId', () => {
    expect(adaptApplicationDeploymentSummary({})).toBeNull();
    expect(adaptApplicationDeploymentSummary(null)).toBeNull();
  });

  it('accepts snake_case aliases', () => {
    const summary = adaptApplicationDeploymentSummary({
      app_id: 'a1',
      display_status: 'running',
      total_deployments: 3,
      production_url: 'https://prod.example',
      deployment_health: 'healthy',
      monitoring_status: 'pending',
      cost_status: 'unavailable',
      resume_deployment_id: 'd9',
      last_deployed_at: '2024-02-01',
    });
    expect(summary).not.toBeNull();
    expect(summary!.displayStatus).toBe('running');
    expect(summary!.totalDeployments).toBe(3);
    expect(summary!.productionUrl).toBe('https://prod.example');
    expect(summary!.deploymentHealth).toBe('healthy');
    expect(summary!.monitoringStatus).toBe('pending');
    expect(summary!.costStatus).toBe('unavailable');
    expect(summary!.resumeDeploymentId).toBe('d9');
    expect(summary!.lastDeployedAt).toBe('2024-02-01');
  });
});

describe('adaptMonitoringTarget', () => {
  it('returns null when both ids are missing', () => {
    expect(adaptMonitoringTarget({})).toBeNull();
    expect(adaptMonitoringTarget(null)).toBeNull();
  });

  it('defaults the region', () => {
    const t = adaptMonitoringTarget({ deploymentId: 'd1', appId: 'a1' });
    expect(t).not.toBeNull();
    expect(t!.region).toBe('us-east-1');
    expect(t!.resourceHints).toEqual({});
  });
});

describe('adaptDeploymentTimeline', () => {
  it('returns null when deploymentId is missing', () => {
    expect(adaptDeploymentTimeline({})).toBeNull();
    expect(adaptDeploymentTimeline(null)).toBeNull();
  });

  it('normalizes events and component URLs', () => {
    const t = adaptDeploymentTimeline({
      deploymentId: 'd1',
      appId: 'a1',
      status: 'succeeded',
      url: 'https://x',
      frontendUrl: 'https://frontend.example',
      backendUrl: 'https://api.example',
      events: [
        {
          stage: 'build',
          message: 'done',
          status: 'success',
          timestamp: '2024-01-01T00:00:00',
          componentId: 'fe',
        },
      ],
      componentRuns: [{ componentId: 'fe', type: 'frontend' }],
      health: 'healthy',
      monitoringStatus: 'available',
      costStatus: 'pending',
      isFinalized: true,
    });
    expect(t).not.toBeNull();
    expect(t!.events[0].status).toBe('succeeded');
    expect(t!.frontendUrl).toBe('https://frontend.example');
    expect(t!.backendUrl).toBe('https://api.example');
    expect(t!.componentRuns).toHaveLength(1);
  });
});

describe('adaptDeploymentLogsResponse', () => {
  it('handles the canonical shape', () => {
    const r = adaptDeploymentLogsResponse({
      deploymentId: 'd1',
      logs: [
        { id: 'l1', timestamp: 't1', message: 'm', stage: 'build', level: 'info' },
      ],
      count: 1,
    });
    expect(r.deploymentId).toBe('d1');
    expect(r.count).toBe(1);
    expect(r.logs[0].message).toBe('m');
  });

  it('handles legacy snake_case deployment_id + logs[]', () => {
    const r = adaptDeploymentLogsResponse({
      deployment_id: 'd1',
      component_id: 'fe',
      logs: [
        { id: 'l1', timestamp: 't1', message: 'm', component_id: 'fe' },
      ],
    });
    expect(r.deploymentId).toBe('d1');
    expect(r.componentId).toBe('fe');
    expect(r.logs[0].componentId).toBe('fe');
  });

  it('handles the oldest shape: a raw string[]', () => {
    const r = adaptDeploymentLogsResponse(['line one', 'line two'], 'd1');
    expect(r.deploymentId).toBe('d1');
    expect(r.count).toBe(2);
    expect(r.logs[0].message).toBe('line one');
    expect(r.logs[1].message).toBe('line two');
  });

  it('degrades gracefully on nonsense input', () => {
    const r = adaptDeploymentLogsResponse(null, 'dX');
    expect(r.deploymentId).toBe('dX');
    expect(r.logs).toEqual([]);
    expect(r.count).toBe(0);
  });
});

// ---------------------------------------------------------------------------
// Deployment-truth resolver — the real UX contract
// ---------------------------------------------------------------------------

function makeSummary(overrides: Partial<ApplicationDeploymentSummary> = {}): ApplicationDeploymentSummary {
  return {
    appId: 'a1',
    activeDeployment: null,
    activeDeploymentCount: 0,
    latestDeployment: null,
    currentProductionDeployment: null,
    latestFailedDeployment: null,
    resumeDeploymentId: null,
    productionUrl: null,
    deploymentHealth: 'unknown',
    monitoringStatus: 'unavailable',
    costStatus: 'unavailable',
    monitoringTarget: null,
    displayStatus: 'pending',
    lastDeployedAt: null,
    totalDeployments: 0,
    ...overrides,
  };
}

function makeDeployment(overrides: Partial<DeploymentSummary> = {}): DeploymentSummary {
  return {
    deploymentId: 'd1',
    appId: 'a1',
    userId: 'u1',
    status: 'succeeded',
    rawStatus: 'succeeded',
    progress: 100,
    currentStep: null,
    url: null,
    deploymentMode: null,
    isProduction: false,
    isActive: false,
    isRollback: false,
    version: null,
    commitSha: null,
    commitMessage: null,
    branch: null,
    trigger: null,
    createdAt: null,
    updatedAt: null,
    completedAt: null,
    errorDetails: null,
    ...overrides,
  };
}

describe('resolveFromSummary', () => {
  it('empty app renders the empty state', () => {
    const d = resolveFromSummary(makeSummary());
    expect(d.source).toBe('summary');
    expect(d.isEmpty).toBe(true);
    expect(d.resumeHref).toBe('/applications/a1');
    expect(d.hasActiveDeployment).toBe(false);
    expect(d.productionUrl).toBeNull();
  });

  it('active run -> resume goes to that run', () => {
    const active = makeDeployment({ deploymentId: 'd-active', status: 'running' });
    const d = resolveFromSummary(
      makeSummary({
        displayStatus: 'running',
        activeDeployment: active,
        activeDeploymentCount: 1,
        resumeDeploymentId: 'd-active',
        totalDeployments: 1,
      }),
    );
    expect(d.status).toBe('running');
    expect(d.hasActiveDeployment).toBe(true);
    expect(d.resumeDeploymentId).toBe('d-active');
    expect(d.resumeHref).toBe('/deployments/d-active');
    expect(d.badge.live).toBe(true);
  });

  it('failed latest + older production -> both signals visible', () => {
    const production = makeDeployment({
      deploymentId: 'd-prod',
      status: 'succeeded',
      url: 'https://prod.example',
      isProduction: true,
    });
    const failed = makeDeployment({
      deploymentId: 'd-fail',
      status: 'failed',
    });
    const d = resolveFromSummary(
      makeSummary({
        displayStatus: 'failed',
        latestDeployment: failed,
        currentProductionDeployment: production,
        latestFailedDeployment: failed,
        resumeDeploymentId: 'd-fail',
        productionUrl: 'https://prod.example',
        deploymentHealth: 'degraded',
        monitoringStatus: 'available',
        costStatus: 'available',
        totalDeployments: 2,
        lastDeployedAt: '2024-01-02',
      }),
    );
    expect(d.status).toBe('failed');
    expect(d.productionUrl).toBe('https://prod.example');
    expect(d.hasFailureBadge).toBe(true);
    expect(d.resumeHref).toBe('/deployments/d-fail');
    expect(d.deploymentHealth).toBe('degraded');
    expect(d.monitoringStatus).toBe('available');
  });

  it('awaiting_approval dominates over a stale running run', () => {
    const active = makeDeployment({
      deploymentId: 'd-gate',
      status: 'awaiting_approval',
    });
    const d = resolveFromSummary(
      makeSummary({
        displayStatus: 'awaiting_approval',
        activeDeployment: active,
        activeDeploymentCount: 2,
        resumeDeploymentId: 'd-gate',
        totalDeployments: 2,
      }),
    );
    expect(d.status).toBe('awaiting_approval');
    expect(d.label).toBe('Awaiting approval');
    expect(d.badge.live).toBe(true);
    expect(d.activeDeploymentCount).toBe(2);
  });
});

describe('resolveFromApplication (legacy fallback)', () => {
  const base: Application = {
    appId: 'a1',
    tenantId: 't1',
    name: 'Legacy',
    sourceType: 'github',
    techStack: 'Node.js',
    createdByUserId: 'u1',
    createdAt: '2024-01-01',
    updatedAt: '2024-01-02',
    environments: [],
  };

  it('no environments -> empty state', () => {
    const d = resolveFromApplication(base);
    expect(d.source).toBe('fallback');
    expect(d.isEmpty).toBe(true);
    expect(d.status).toBe('pending');
  });

  it('deploying env -> running state with live badge', () => {
    const d = resolveFromApplication({
      ...base,
      environments: [
        {
          envId: 'e1',
          name: 'prod',
          region: 'us-east-1',
          status: 'deploying',
          desiredResources: { vcpu: 1, memoryGb: 1, minReplicas: 1, maxReplicas: 1 },
        },
      ],
    });
    expect(d.status).toBe('running');
    expect(d.badge.live).toBe(true);
    expect(d.hasActiveDeployment).toBe(true);
  });

  it('failed env -> failed state with failure badge', () => {
    const d = resolveFromApplication({
      ...base,
      environments: [
        {
          envId: 'e1',
          name: 'prod',
          region: 'us-east-1',
          status: 'failed',
          desiredResources: { vcpu: 1, memoryGb: 1, minReplicas: 1, maxReplicas: 1 },
        },
      ],
    });
    expect(d.status).toBe('failed');
    expect(d.hasFailureBadge).toBe(true);
  });
});

describe('resolveDeploymentDisplay (top-level entry)', () => {
  const baseApp: Application = {
    appId: 'a1',
    tenantId: 't1',
    name: 'X',
    sourceType: 'github',
    techStack: 'Node.js',
    createdByUserId: 'u1',
    createdAt: '2024-01-01',
    updatedAt: '2024-01-02',
    environments: [],
  };

  it('prefers the canonical summary when present', () => {
    const d = resolveDeploymentDisplay({
      ...baseApp,
      deploymentSummary: makeSummary({
        displayStatus: 'succeeded',
        productionUrl: 'https://prod.example',
        totalDeployments: 1,
      }),
    });
    expect(d.source).toBe('summary');
    expect(d.status).toBe('succeeded');
    expect(d.productionUrl).toBe('https://prod.example');
  });

  it('falls back to environments-based heuristic when summary is null', () => {
    const d = resolveDeploymentDisplay({ ...baseApp, deploymentSummary: null });
    expect(d.source).toBe('fallback');
  });
});
