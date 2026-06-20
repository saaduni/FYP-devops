import { Suspense } from 'react';
import { PageContainer } from '@/components/layout/PageContainer';
import { getDeployments } from '@/lib/data/deployments';
import { getApplications } from '@/lib/data/applications';
import { DeploymentsList } from '@/components/deployments/DeploymentsList';
import { DeploymentResumeBanner } from '@/components/deployments';
import { resolveDeploymentDisplay } from '@/lib/data';
import type { DeploymentStatus } from '@/types';

interface DeploymentsPageProps {
  searchParams: Promise<{
    appId?: string;
    envId?: string;
    status?: DeploymentStatus;
    startDate?: string;
    endDate?: string;
    page?: string;
  }>;
}

/**
 * Deployments List Page - Server Component
 * Displays all deployments with filters for application, environment, status, and date range
 * Requirements: 7.1
 */
export default async function DeploymentsPage({ searchParams }: DeploymentsPageProps) {
  const params = await searchParams;
  
  // Parse filters from search params
  const filters = {
    appId: params.appId,
    envId: params.envId,
    status: params.status,
    startDate: params.startDate,
    endDate: params.endDate,
    page: params.page ? parseInt(params.page, 10) : 1,
    limit: 10,
  };

  // Fetch deployments and applications in parallel
  const [deploymentsResponse, applications] = await Promise.all([
    getDeployments(filters).catch(() => ({ data: [], pagination: { page: 1, limit: 10, total: 0, totalPages: 0 } })),
    getApplications().catch(() => []),
  ]);

  return (
    <PageContainer>
      <div className="space-y-6">
        {/* Header */}
        <div>
          <h1 className="text-2xl font-semibold text-foreground">Deployments</h1>
          <p className="text-foreground-secondary mt-1">
            Monitor and manage your deployment history
          </p>
        </div>

        {/* Surface the first app with an in-flight deployment at the top
            of the list. Gives users a 1-click resume path even when they
            started the deploy on a different page and came back here.  */}
        {(() => {
          const appWithActive = applications.find((app) => {
            const d = resolveDeploymentDisplay(app);
            return d.hasActiveDeployment;
          });
          if (!appWithActive) return null;
          return (
            <DeploymentResumeBanner
              display={resolveDeploymentDisplay(appWithActive)}
              appName={appWithActive.name}
            />
          );
        })()}

        {/* Deployments List with Filters */}
        <Suspense fallback={<DeploymentsListSkeleton />}>
          <DeploymentsList
            deployments={deploymentsResponse.data}
            pagination={deploymentsResponse.pagination}
            applications={applications}
            currentFilters={filters}
          />
        </Suspense>
      </div>
    </PageContainer>
  );
}

function DeploymentsListSkeleton() {
  return (
    <div className="space-y-4">
      {/* Filter Bar Skeleton */}
      <div className="flex flex-wrap items-center gap-4">
        <div className="h-10 w-48 bg-[var(--background-tertiary)] rounded animate-pulse" />
        <div className="h-10 w-36 bg-[var(--background-tertiary)] rounded animate-pulse" />
        <div className="h-10 w-36 bg-[var(--background-tertiary)] rounded animate-pulse" />
        <div className="h-10 w-48 bg-[var(--background-tertiary)] rounded animate-pulse" />
      </div>
      {/* Table Skeleton */}
      <div className="rounded-lg border border-[var(--border-default)] overflow-hidden">
        <div className="h-12 bg-[var(--background-tertiary)] border-b border-[var(--border-default)]" />
        {[1, 2, 3, 4, 5].map((i) => (
          <div key={i} className="h-16 bg-[var(--background-secondary)] border-b border-[var(--border-default)] last:border-b-0" />
        ))}
      </div>
      {/* Pagination Skeleton */}
      <div className="flex justify-between items-center">
        <div className="h-5 w-32 bg-[var(--background-tertiary)] rounded animate-pulse" />
        <div className="flex gap-2">
          <div className="h-10 w-24 bg-[var(--background-tertiary)] rounded animate-pulse" />
          <div className="h-10 w-24 bg-[var(--background-tertiary)] rounded animate-pulse" />
        </div>
      </div>
    </div>
  );
}
