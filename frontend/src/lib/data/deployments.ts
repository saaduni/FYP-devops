import { cookies } from 'next/headers';
import type {
  CanonicalDeploymentLogsResponse,
  CanonicalStatus,
  Deployment,
  DeploymentPlan,
  DeploymentFilters,
  DeploymentTimeline,
  PaginatedResponse,
} from '@/types';
import { normalizeStatus } from '@/types';
import {
  adaptDeploymentLogsResponse,
  adaptDeploymentTimeline,
} from './adapters';

const API_URL = process.env.API_URL || 'http://localhost:8000/api';

async function fetchWithTimeout(input: string, init: RequestInit, timeoutMs: number = 20000) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(input, { ...init, signal: controller.signal });
  } finally {
    clearTimeout(timeoutId);
  }
}

/**
 * Deployment record enriched with canonical status + timeline the backend
 * attaches on GET /deployments/{id}. Callers that need only the status
 * rollup can read `canonicalStatus` directly without re-normalizing.
 */
export interface CanonicalDeployment extends Deployment {
  canonicalStatus: CanonicalStatus;
  timeline?: DeploymentTimeline | null;
  monitoringTarget?: unknown;
}

/**
 * Get the auth token from cookies
 */
async function getAuthToken(): Promise<string | undefined> {
  const cookieStore = await cookies();
  return cookieStore.get('auth_token')?.value;
}

/**
 * Fetch deployments with optional filters
 * Uses shorter cache time (10 seconds) since deployments change frequently
 */
export async function getDeployments(
  filters?: DeploymentFilters
): Promise<PaginatedResponse<Deployment>> {
  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const params = new URLSearchParams();

  if (filters) {
    if (filters.appId) params.set('app_id', filters.appId);
    if (filters.status) params.set('status_filter', filters.status);
    if (filters.page) params.set('page', filters.page.toString());
    if (filters.limit) params.set('limit', filters.limit.toString());
  }

  const url = `${API_URL}/deployments${params.toString() ? `?${params}` : ''}`;

  const response = await fetchWithTimeout(url, {
    headers: { 'Authorization': `Bearer ${token}` },
    cache: 'no-store',
  });

  if (!response.ok) {
    throw new Error('Failed to fetch deployments');
  }

  return response.json();
}

/**
 * Fetch a single deployment by ID
 */
export async function getDeployment(deploymentId: string): Promise<Deployment> {
  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetchWithTimeout(`${API_URL}/deployments/${deploymentId}`, {
    headers: { 'Authorization': `Bearer ${token}` },
    cache: 'no-store',
  });

  if (!response.ok) {
    if (response.status === 404) {
      throw new Error('Deployment not found');
    }
    throw new Error('Failed to fetch deployment');
  }

  return response.json();
}

/**
 * Fetch recent deployments for dashboard
 */
export async function getRecentDeployments(limit: number = 5): Promise<Deployment[]> {
  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetchWithTimeout(`${API_URL}/deployments/recent?limit=${limit}`, {
    headers: { 'Authorization': `Bearer ${token}` },
    cache: 'no-store',
  });

  if (!response.ok) {
    throw new Error('Failed to fetch recent deployments');
  }

  return response.json();
}

/**
 * Fetch deployment logs
 */
export async function getDeploymentLogs(deploymentId: string): Promise<string[]> {
  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(`${API_URL}/deployments/${deploymentId}/logs`, {
    headers: { 'Authorization': `Bearer ${token}` },
    cache: 'no-store',
  });

  if (!response.ok) {
    throw new Error('Failed to fetch deployment logs');
  }

  return response.json();
}

/**
 * Fetch a deployment plan by ID
 */
export async function getPlan(planId: string): Promise<DeploymentPlan> {
  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(`${API_URL}/plans/${planId}`, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { tags: [`plan-${planId}`] },
  });

  if (!response.ok) {
    if (response.status === 404) {
      throw new Error('Plan not found');
    }
    throw new Error('Failed to fetch plan');
  }

  return response.json();
}

/**
 * Get deployment statistics for dashboard
 */
export async function getDeploymentStats(): Promise<{
  total: number;
  active: number;
  succeeded: number;
  failed: number;
  successRate: number;
}> {
  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(`${API_URL}/deployments/stats`, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { revalidate: 30 },
  });

  if (!response.ok) {
    throw new Error('Failed to fetch deployment stats');
  }

  return response.json();
}

/**
 * Get deployments for a specific application
 */
export async function getApplicationDeployments(
  appId: string,
  limit: number = 10
): Promise<Deployment[]> {
  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(
    `${API_URL}/deployments?app_id=${appId}&limit=${limit}`,
    {
      headers: { 'Authorization': `Bearer ${token}` },
      cache: 'no-store',
    }
  );

  if (!response.ok) {
    throw new Error('Failed to fetch application deployments');
  }

  const result = await response.json();
  // Backend returns paginated { data: [], pagination: {} } format
  return Array.isArray(result) ? result : (result.data || []);
}

// ---------------------------------------------------------------------------
// F2 canonical fetchers
// ---------------------------------------------------------------------------

/**
 * Fetch a single deployment enriched with the B1 canonical envelope:
 * ``canonicalStatus``, ``timeline``, ``monitoringTarget``. Falls back
 * gracefully if the backend omits the enriched fields (older records).
 *
 * Always short-cache (5s) so an in-flight deployment's page refreshes
 * near-realtime without the client having to poll.
 */
export async function getDeploymentCanonical(
  deploymentId: string,
): Promise<CanonicalDeployment> {
  const token = await getAuthToken();
  if (!token) throw new Error('Authentication required');

  const response = await fetch(`${API_URL}/deployments/${deploymentId}`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: 'no-store',
  });

  if (!response.ok) {
    if (response.status === 404) throw new Error('Deployment not found');
    throw new Error('Failed to fetch deployment');
  }

  const raw = (await response.json()) as Record<string, unknown>;
  const timeline = adaptDeploymentTimeline(raw.timeline);
  const canonical = normalizeStatus(
    (raw.canonicalStatus as string | undefined) ?? (raw.status as string | undefined),
  );

  return {
    ...(raw as unknown as Deployment),
    canonicalStatus: canonical,
    timeline,
    monitoringTarget: raw.monitoringTarget ?? raw.monitoring_target ?? null,
  };
}

/**
 * Fetch deployment logs in the canonical shape. Tolerant of the three
 * legacy response shapes the backend has emitted over time (see
 * `adaptDeploymentLogsResponse`). This is the single entry point every
 * log consumer should use — no component should parse raw `string[]`
 * payloads anymore.
 */
export async function getDeploymentLogsCanonical(
  deploymentId: string,
  opts: { componentId?: string; limit?: number } = {},
): Promise<CanonicalDeploymentLogsResponse> {
  const token = await getAuthToken();
  if (!token) throw new Error('Authentication required');

  const params = new URLSearchParams();
  if (opts.componentId) params.set('component_id', opts.componentId);
  if (opts.limit) params.set('limit', String(opts.limit));
  const query = params.toString() ? `?${params}` : '';

  const response = await fetch(
    `${API_URL}/deployments/${deploymentId}/logs${query}`,
    {
      headers: { Authorization: `Bearer ${token}` },
      // Logs must be live: the LogViewer polls /logs every 3s when the
      // WebSocket drops, and any cache here causes duplicate/stale lines.
      cache: 'no-store',
    },
  );

  if (!response.ok) {
    throw new Error('Failed to fetch deployment logs');
  }

  return adaptDeploymentLogsResponse(await response.json(), deploymentId);
}
