import { Suspense } from 'react';
import { PageContainer } from '@/components/layout/PageContainer';
import { MonitoringOverview } from '@/components/monitoring/MonitoringOverview';
import { RouteAutoRefresh } from '@/components/shared/RouteAutoRefresh';
import { cookies } from 'next/headers';

const API_URL = process.env.API_URL || 'http://localhost:8000/api';

async function getAuthToken(): Promise<string | undefined> {
  const cookieStore = await cookies();
  return cookieStore.get('auth_token')?.value;
}

async function getDeployedApps(): Promise<any[]> {
  try {
    const token = await getAuthToken();
    if (!token) return [];

    const response = await fetch(`${API_URL}/deployments?limit=50`, {
      headers: { Authorization: `Bearer ${token}` },
      next: { revalidate: 30 },
    });

    if (!response.ok) return [];

    const result = await response.json();
    const deployments = Array.isArray(result) ? result : result.data || [];

    // Filter to only succeeded/completed deployments with URLs
    return deployments.filter(
      (d: any) =>
        (d.status === 'succeeded' || d.status === 'completed') && d.url
    );
  } catch {
    return [];
  }
}

/**
 * Monitoring Dashboard Page
 * Shows real-time metrics from the tenant's AWS account for deployed applications.
 */
export default async function MonitoringPage() {
  const deployedApps = await getDeployedApps();

  return (
    <PageContainer>
      <RouteAutoRefresh intervalMs={30000} />
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-semibold text-[var(--text-primary)]">
              Monitoring
            </h1>
            <p className="text-sm text-[var(--text-secondary)] mt-1">
              Monitor resource metrics, costs, and application health
            </p>
          </div>
        </div>

        <Suspense fallback={<MonitoringDashboardSkeleton />}>
          <MonitoringOverview deployments={deployedApps} />
        </Suspense>
      </div>
    </PageContainer>
  );
}

function MonitoringDashboardSkeleton() {
  return (
    <div className="space-y-6 animate-pulse">
      <div className="h-10 bg-[var(--background-tertiary)] rounded-lg w-96" />
      <div className="h-10 bg-[var(--background-tertiary)] rounded-lg w-48" />
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {[...Array(6)].map((_, i) => (
          <div key={i} className="h-64 bg-[var(--background-tertiary)] rounded-lg" />
        ))}
      </div>
    </div>
  );
}
