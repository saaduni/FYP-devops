import { cookies } from 'next/headers';
import type {
  Application,
  ApplicationComponentSummary,
  Environment,
} from '@/types';
import { adaptApplicationDeploymentSummary } from './adapters';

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
 * Normalize a raw backend application payload:
 *   - Routes `deploymentSummary` (B1 canonical contract) through the typed
 *     adapter so the frontend never sees legacy snake_case keys.
 *   - Guarantees `environments` is an array so callers can iterate safely.
 *
 * Accepts unknown to be tolerant of older backend versions that might
 * omit fields entirely.
 */
function adaptComponentSummary(raw: unknown): ApplicationComponentSummary | null {
  if (!raw || typeof raw !== 'object') return null;
  const r = raw as Record<string, unknown>;
  const id = (r.componentAppId ?? r.component_app_id) as string | undefined;
  if (!id) return null;
  return {
    componentAppId: id,
    componentId: (r.componentId ?? r.component_id ?? null) as string | null,
    componentType: (r.componentType ?? r.component_type ?? null) as
      | ApplicationComponentSummary['componentType']
      | null,
    componentPath: (r.componentPath ?? r.component_path ?? null) as string | null,
    name: (r.name ?? null) as string | null,
    url: (r.url ?? null) as string | null,
    status: (r.status ?? null) as string | null,
    latestDeploymentId: (r.latestDeploymentId ?? r.latest_deployment_id ?? null) as string | null,
  };
}

function adaptApplication(raw: unknown): Application {
  const r = (raw ?? {}) as Record<string, unknown>;

  // Normalize fullstack component children. The backend attaches these
  // on both the list and detail endpoints under `components[]`; we run
  // them through a strict adapter so the card/detail page never see a
  // half-shaped payload.
  const rawComponents = Array.isArray(r.components) ? r.components : [];
  const components = rawComponents
    .map(adaptComponentSummary)
    .filter((c): c is ApplicationComponentSummary => c !== null);

  return {
    ...(r as unknown as Application),
    environments: Array.isArray(r.environments)
      ? (r.environments as Application['environments'])
      : [],
    deploymentSummary:
      adaptApplicationDeploymentSummary(r.deploymentSummary) ?? null,
    components: components.length > 0 ? components : undefined,
    // Trust the backend flag but also infer from children so a legacy
    // backend that forgets the flag still renders correctly.
    isFullstack: Boolean(r.isFullstack) || components.length > 0,
  };
}

/**
 * Get the auth token from cookies
 */
async function getAuthToken(): Promise<string | undefined> {
  const cookieStore = await cookies();
  return cookieStore.get('auth_token')?.value;
}

/**
 * Fetch all applications for the current user's tenant
 * Uses Next.js fetch with 60-second cache revalidation
 */
export async function getApplications(): Promise<Application[]> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetchWithTimeout(`${API_URL}/applications`, {
    headers: { 'Authorization': `Bearer ${token}` },
    // No cache. Even a 5s TTL produced stale app cards after deploys that
    // forced users to hard-reload. Deployment state is the canonical
    // source of truth for the list and must be live.
    cache: 'no-store',
  });

  if (!response.ok) {
    throw new Error('Failed to fetch applications');
  }

  const payload = (await response.json()) as unknown;
  const list = Array.isArray(payload) ? payload : [];
  return list.map(adaptApplication);
}

/**
 * Fetch a single application by ID
 * Uses Next.js fetch with tag-based cache invalidation
 */
export async function getApplication(appId: string): Promise<Application> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetchWithTimeout(`${API_URL}/applications/${appId}`, {
    headers: { 'Authorization': `Bearer ${token}` },
    // No cache — see comment on getApplications(). The detail page drives
    // the deployment-truth banner and the fullstack component drill-in;
    // both must reflect the current backend state instantly.
    cache: 'no-store',
  });

  if (!response.ok) {
    if (response.status === 404) {
      throw new Error('Application not found');
    }
    throw new Error('Failed to fetch application');
  }

  return adaptApplication(await response.json());
}

/**
 * Fetch environments for an application
 */
export async function getEnvironments(appId: string): Promise<Environment[]> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(`${API_URL}/applications/${appId}/environments`, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { tags: [`application-${appId}-environments`], revalidate: 30 },
  });

  if (!response.ok) {
    throw new Error('Failed to fetch environments');
  }

  return response.json();
}

/**
 * Fetch a single environment by ID
 */
export async function getEnvironment(appId: string, envId: string): Promise<Environment> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(`${API_URL}/applications/${appId}/environments/${envId}`, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { tags: [`environment-${envId}`], revalidate: 30 },
  });

  if (!response.ok) {
    if (response.status === 404) {
      throw new Error('Environment not found');
    }
    throw new Error('Failed to fetch environment');
  }

  return response.json();
}

/**
 * Get application statistics for dashboard
 */
export async function getApplicationStats(): Promise<{
  total: number;
  active: number;
  deploying: number;
  failed: number;
}> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(`${API_URL}/applications/stats`, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { revalidate: 30 },
  });

  if (!response.ok) {
    throw new Error('Failed to fetch application stats');
  }

  return response.json();
}
