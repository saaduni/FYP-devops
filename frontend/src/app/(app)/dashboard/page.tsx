import { Suspense } from 'react';
import { PageContainer } from '@/components/layout/PageContainer';
import { StatCard } from '@/components/dashboard/StatCard';
import { getDashboardStats } from '@/lib/data/metrics';
import { getApplications } from '@/lib/data/applications';
import { getRecentDeployments } from '@/lib/data/deployments';
import { RecentDeployments } from '@/components/dashboard/RecentDeployments';
import { ApplicationsOverview } from '@/components/dashboard/ApplicationsOverview';
import { DashboardCommandCenter } from '@/components/dashboard/DashboardCommandCenter';

// Icons for stat cards
function AppIcon() {
  return (
    <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M6.429 9.75L2.25 12l4.179 2.25m0-4.5l5.571 3 5.571-3m-11.142 0L2.25 7.5 12 2.25l9.75 5.25-4.179 2.25m0 0L21.75 12l-4.179 2.25m0 0l4.179 2.25L12 21.75 2.25 16.5l4.179-2.25m11.142 0l-5.571 3-5.571-3" />
    </svg>
  );
}

function DeployIcon() {
  return (
    <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M3 8.25V18a2.25 2.25 0 002.25 2.25h13.5A2.25 2.25 0 0021 18V8.25m-18 0V6a2.25 2.25 0 012.25-2.25h13.5A2.25 2.25 0 0121 6v2.25m-18 0h18M5.25 6h.008v.008H5.25V6zM7.5 6h.008v.008H7.5V6zm2.25 0h.008v.008H9.75V6z" />
    </svg>
  );
}

function CostIcon() {
  return (
    <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M12 6v12m-3-2.818l.879.659c1.171.879 3.07.879 4.242 0 1.172-.879 1.172-2.303 0-3.182C13.536 12.219 12.768 12 12 12c-.725 0-1.45-.22-2.003-.659-1.106-.879-1.106-2.303 0-3.182s2.9-.879 4.006 0l.415.33M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
    </svg>
  );
}

function SuccessIcon() {
  return (
    <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M9 12.75L11.25 15 15 9.75M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
    </svg>
  );
}

/**
 * Dashboard Page - Server Component
 * Main overview page displaying deployment statistics and recent activity
 * Requirements: 3.1, 3.2, 3.3
 */
export default async function DashboardPage() {
  // Fetch data in parallel using Server Component
  const [stats, applications, recentDeployments] = await Promise.all([
    getDashboardStats().catch(() => ({
      totalApplications: 0,
      activeDeployments: 0,
      monthlyCost: 0,
      successRate: 0,
    })),
    getApplications().catch(() => []),
    getRecentDeployments(5).catch(() => []),
  ]);

  return (
    <PageContainer>
      <div className="space-y-8">
        {/* Header */}
        <div>
          <h1 className="text-2xl font-semibold text-foreground">Dashboard</h1>
          <p className="text-foreground-secondary mt-1">
            Overview of your deployments and applications
          </p>
        </div>

        {/* Stats Grid */}
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          <StatCard
            title="Total Applications"
            value={stats.totalApplications}
            icon={<AppIcon />}
          />
          <StatCard
            title="Active Deployments"
            value={stats.activeDeployments}
            icon={<DeployIcon />}
          />
          <StatCard
            title="Monthly Cost"
            value={`$${stats.monthlyCost.toLocaleString()}`}
            icon={<CostIcon />}
          />
          <StatCard
            title="Success Rate"
            value={`${stats.successRate}%`}
            icon={<SuccessIcon />}
          />
        </div>

        <DashboardCommandCenter applications={applications} />

        {/* Main Content Grid */}
        <div className="grid gap-6 lg:grid-cols-2">
          {/* Recent Deployments */}
          <Suspense fallback={<DeploymentsSkeleton />}>
            <RecentDeployments initialDeployments={recentDeployments} />
          </Suspense>

          {/* Applications Overview */}
          <Suspense fallback={<ApplicationsSkeleton />}>
            <ApplicationsOverview applications={applications} />
          </Suspense>
        </div>
      </div>
    </PageContainer>
  );
}

function DeploymentsSkeleton() {
  return (
    <div className="rounded-lg border border-border bg-background-secondary p-6">
      <div className="h-6 w-40 bg-background-tertiary rounded animate-pulse mb-4" />
      <div className="space-y-3">
        {[1, 2, 3].map((i) => (
          <div key={i} className="h-16 bg-background-tertiary rounded animate-pulse" />
        ))}
      </div>
    </div>
  );
}

function ApplicationsSkeleton() {
  return (
    <div className="rounded-lg border border-border bg-background-secondary p-6">
      <div className="h-6 w-40 bg-background-tertiary rounded animate-pulse mb-4" />
      <div className="grid gap-3 sm:grid-cols-2">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="h-24 bg-background-tertiary rounded animate-pulse" />
        ))}
      </div>
    </div>
  );
}
