import { Suspense } from 'react';
import { notFound } from 'next/navigation';
import { getApplications } from '@/lib/data/applications';
import { MonitoringDashboard } from '@/components/monitoring/MonitoringDashboard';

interface MonitoringEnvPageProps {
  params: Promise<{ envId: string }>;
}

/**
 * Environment-specific Monitoring Page
 * Shows monitoring dashboard pre-selected to a specific environment.
 * Requirements: 9.1
 */
export default async function MonitoringEnvPage({ params }: MonitoringEnvPageProps) {
  const { envId } = await params;
  
  // Fetch applications to get environments
  const applications = await getApplications();
  
  // Extract all environments from applications
  const environments = applications.flatMap(app => 
    app.environments.map(env => ({
      ...env,
      appId: app.appId,
      appName: app.name,
    }))
  );

  // Check if the requested environment exists
  const targetEnv = environments.find(env => env.envId === envId);
  if (!targetEnv) {
    notFound();
  }

  // Reorder environments so the target is first (will be selected by default)
  const reorderedEnvironments = [
    targetEnv,
    ...environments.filter(env => env.envId !== envId),
  ];

  return (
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
        <MonitoringDashboard environments={reorderedEnvironments} />
      </Suspense>
    </div>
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
