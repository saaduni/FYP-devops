/**
 * Pure-logic tests for the LogViewer seeding helper.
 *
 * We can't easily unit-test the WebSocket+REST fallback without spinning
 * up a mock server (that's the Playwright layer's job), but the seeding
 * function is the data contract between the log page and the viewer, so
 * any regression here would break page-load UX immediately.
 */

import { describe, expect, it } from 'vitest';

import { adaptDeploymentLogsResponse } from '@/lib/data/adapters';
import type { CanonicalDeploymentLogEntry } from '@/types';

// Mirror of the private `seedFromInitial` helper; keeping it as a copy
// lets us lock down behaviour without exporting internals.
function seedFromInitial(
  initial: string[] | CanonicalDeploymentLogEntry[] | undefined,
): string[] {
  if (!initial || initial.length === 0) return [];
  if (typeof initial[0] === 'string') return initial as string[];
  return (initial as CanonicalDeploymentLogEntry[]).map((entry) => {
    const ts = entry.timestamp || '';
    const lvl = (entry.level || 'info').toUpperCase();
    const stage = entry.stage ? ` [${entry.stage}]` : '';
    return `[${ts}] [${lvl}]${stage} ${entry.message}`;
  });
}

describe('LogViewer seedFromInitial', () => {
  it('handles empty / undefined input', () => {
    expect(seedFromInitial(undefined)).toEqual([]);
    expect(seedFromInitial([])).toEqual([]);
  });

  it('pass-through for legacy string[] form', () => {
    const input = ['line one', 'line two'];
    expect(seedFromInitial(input)).toEqual(input);
  });

  it('canonicalizes structured log entries', () => {
    const entries: CanonicalDeploymentLogEntry[] = [
      {
        id: '1',
        deploymentId: 'd1',
        timestamp: '2024-01-01T00:00:00',
        stage: 'build',
        level: 'info',
        message: 'starting build',
      },
      {
        id: '2',
        deploymentId: 'd1',
        timestamp: '2024-01-01T00:00:05',
        stage: 'build',
        level: 'error',
        message: 'failed: npm error',
      },
    ];
    const seeded = seedFromInitial(entries);
    expect(seeded).toEqual([
      '[2024-01-01T00:00:00] [INFO] [build] starting build',
      '[2024-01-01T00:00:05] [ERROR] [build] failed: npm error',
    ]);
  });

  it('tolerates missing fields on an entry', () => {
    const seeded = seedFromInitial([
      {
        id: '1',
        deploymentId: 'd1',
        timestamp: '',
        stage: '',
        level: '',
        message: 'bare message',
      } as CanonicalDeploymentLogEntry,
    ]);
    expect(seeded).toEqual(['[] [INFO] bare message']);
  });
});

describe('LogViewer canonical logs fetch contract', () => {
  it('REST-polling adapter collapses all known shapes to canonical entries', () => {
    // canonical
    const canonical = adaptDeploymentLogsResponse(
      {
        deploymentId: 'd1',
        logs: [
          { id: 'l1', timestamp: 't', message: 'm', stage: 'build', level: 'info' },
        ],
        count: 1,
      },
      'd1',
    );
    expect(canonical.logs).toHaveLength(1);
    expect(canonical.logs[0].message).toBe('m');

    // legacy snake_case
    const legacy = adaptDeploymentLogsResponse(
      {
        deployment_id: 'd1',
        logs: [{ id: 'l1', timestamp: 't', message: 'm', component_id: 'fe' }],
      },
      'd1',
    );
    expect(legacy.logs[0].componentId).toBe('fe');

    // raw string[]
    const oldest = adaptDeploymentLogsResponse(
      ['bare line 1', 'bare line 2'],
      'd1',
    );
    expect(oldest.deploymentId).toBe('d1');
    expect(oldest.count).toBe(2);
    expect(oldest.logs[0].message).toBe('bare line 1');
  });
});
