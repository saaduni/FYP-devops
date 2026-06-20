import { Suspense } from 'react';
import Link from 'next/link';
import { PageContainer } from '@/components/layout/PageContainer';
import { Button } from '@/components/ui/button';
import { getApplications } from '@/lib/data/applications';
import { ApplicationsList } from '@/components/applications/ApplicationsList';
import { Plus } from 'lucide-react';

/**
 * Applications List Page - Server Component
 * Displays all applications with search, filter, and view toggle
 * Requirements: 4.1, 4.2
 */
export default async function ApplicationsPage() {
  const applications = await getApplications().catch(() => []);

  return (
    <PageContainer>
      <div className="space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-semibold text-foreground">Applications</h1>
            <p className="text-foreground-secondary mt-1">
              Manage your deployable applications and environments
            </p>
          </div>
          <Link href="/applications/new">
            <Button>
              <Plus className="h-4 w-4" />
              New Application
            </Button>
          </Link>
        </div>

        {/* Applications List */}
        <Suspense fallback={<ApplicationsListSkeleton />}>
          {applications.length === 0 ? (
            <EmptyState />
          ) : (
            <ApplicationsList applications={applications} />
          )}
        </Suspense>
      </div>
    </PageContainer>
  );
}

/**
 * Empty state when no applications exist
 * Requirements: 4.2
 */
function EmptyState() {
  return (
    <div className="flex flex-col items-center justify-center py-16 px-4 rounded-lg border border-dashed border-[var(--border-default)] bg-[var(--background-secondary)]">
      <div className="mx-auto w-16 h-16 rounded-full bg-[var(--background-tertiary)] flex items-center justify-center mb-4">
        <AppEmptyIcon />
      </div>
      <h3 className="text-lg font-medium text-[var(--text-primary)] mb-2">
        No applications yet
      </h3>
      <p className="text-sm text-[var(--text-secondary)] text-center max-w-md mb-6">
        Create your first application to start deploying your projects to the cloud.
      </p>
      <Link href="/applications/new">
        <Button>
          <Plus className="h-4 w-4" />
          Create your first application
        </Button>
      </Link>
    </div>
  );
}

function ApplicationsListSkeleton() {
  return (
    <div className="space-y-4">
      {/* Search/Filter Bar Skeleton */}
      <div className="flex items-center gap-4">
        <div className="h-10 w-64 bg-[var(--background-tertiary)] rounded animate-pulse" />
        <div className="h-10 w-32 bg-[var(--background-tertiary)] rounded animate-pulse" />
        <div className="ml-auto h-10 w-20 bg-[var(--background-tertiary)] rounded animate-pulse" />
      </div>
      {/* Cards Skeleton */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {[1, 2, 3, 4, 5, 6].map((i) => (
          <div key={i} className="h-40 bg-[var(--background-tertiary)] rounded-lg animate-pulse" />
        ))}
      </div>
    </div>
  );
}

function AppEmptyIcon() {
  return (
    <svg
      className="h-8 w-8 text-[var(--text-tertiary)]"
      fill="none"
      viewBox="0 0 24 24"
      stroke="currentColor"
      strokeWidth={1.5}
    >
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        d="M6.429 9.75L2.25 12l4.179 2.25m0-4.5l5.571 3 5.571-3m-11.142 0L2.25 7.5 12 2.25l9.75 5.25-4.179 2.25m0 0L21.75 12l-4.179 2.25m0 0l4.179 2.25L12 21.75 2.25 16.5l4.179-2.25m11.142 0l-5.571 3-5.571-3"
      />
    </svg>
  );
}
