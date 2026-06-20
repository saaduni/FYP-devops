import { cookies } from 'next/headers';
import type {
  MetricsSummary,
  MetricSeries,
  CostSummary,
  ServiceHealth,
  Incident,
  AIRecommendation,
  TimeRange
} from '@/types';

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
 * Get the auth token from cookies
 */
async function getAuthToken(): Promise<string | undefined> {
  const cookieStore = await cookies();
  return cookieStore.get('auth_token')?.value;
}

/**
 * Fetch metrics summary for an environment
 */
export async function getMetrics(
  envId: string,
  timeRange: TimeRange = '24h'
): Promise<MetricsSummary> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(
    `${API_URL}/monitoring/environments/${envId}/metrics?timeRange=${timeRange}`,
    {
      headers: { 'Authorization': `Bearer ${token}` },
      next: { revalidate: 60 }, // Cache for 1 minute
    }
  );

  if (!response.ok) {
    throw new Error('Failed to fetch metrics');
  }

  return response.json();
}

/**
 * Fetch detailed metric series for charts
 */
export async function getMetricSeries(
  envId: string,
  metricName: string,
  timeRange: TimeRange = '24h'
): Promise<MetricSeries> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(
    `${API_URL}/monitoring/environments/${envId}/metrics/${metricName}?timeRange=${timeRange}`,
    {
      headers: { 'Authorization': `Bearer ${token}` },
      next: { revalidate: 60 },
    }
  );

  if (!response.ok) {
    throw new Error('Failed to fetch metric series');
  }

  return response.json();
}

/**
 * Fetch cost summary for the tenant
 */
export async function getCostSummary(): Promise<CostSummary> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetchWithTimeout(`${API_URL}/monitoring/costs`, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { revalidate: 300 }, // Cache for 5 minutes
  });

  if (!response.ok) {
    throw new Error('Failed to fetch cost summary');
  }

  return response.json();
}

/**
 * Fetch cost breakdown for an environment
 */
export async function getEnvironmentCosts(envId: string): Promise<CostSummary> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(
    `${API_URL}/monitoring/environments/${envId}/costs`,
    {
      headers: { 'Authorization': `Bearer ${token}` },
      next: { revalidate: 300 },
    }
  );

  if (!response.ok) {
    throw new Error('Failed to fetch environment costs');
  }

  return response.json();
}

/**
 * Fetch service health status for an environment
 */
export async function getServiceHealth(envId: string): Promise<ServiceHealth[]> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(
    `${API_URL}/monitoring/environments/${envId}/health`,
    {
      headers: { 'Authorization': `Bearer ${token}` },
      next: { revalidate: 30 }, // Shorter cache for health status
    }
  );

  if (!response.ok) {
    throw new Error('Failed to fetch service health');
  }

  return response.json();
}

/**
 * Fetch recent incidents for an environment
 */
export async function getIncidents(envId: string): Promise<Incident[]> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(
    `${API_URL}/monitoring/environments/${envId}/incidents`,
    {
      headers: { 'Authorization': `Bearer ${token}` },
      next: { revalidate: 60 },
    }
  );

  if (!response.ok) {
    throw new Error('Failed to fetch incidents');
  }

  return response.json();
}

/**
 * Fetch AI recommendations for optimization
 */
export async function getRecommendations(envId?: string): Promise<AIRecommendation[]> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const url = envId
    ? `${API_URL}/monitoring/environments/${envId}/recommendations`
    : `${API_URL}/monitoring/recommendations`;

  const response = await fetch(url, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { revalidate: 300 }, // Cache for 5 minutes
  });

  if (!response.ok) {
    throw new Error('Failed to fetch recommendations');
  }

  return response.json();
}

/**
 * Get dashboard stats summary
 */
export async function getDashboardStats(): Promise<{
  totalApplications: number;
  activeDeployments: number;
  monthlyCost: number;
  successRate: number;
}> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetchWithTimeout(`${API_URL}/monitoring/dashboard`, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { revalidate: 30 },
  });

  if (!response.ok) {
    throw new Error('Failed to fetch dashboard stats');
  }

  return response.json();
}
