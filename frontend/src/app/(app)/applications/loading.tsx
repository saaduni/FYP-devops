import { Skeleton, SkeletonApplicationCard } from "@/components/ui/skeleton";

/**
 * Loading state for the applications list page.
 * Displays skeleton loaders matching applications layout.
 * 
 * Requirements: 14.1 - THE System SHALL display skeleton loaders during content loading
 */
export default function ApplicationsLoading() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading applications">
      {/* Page header */}
      <div className="flex items-center justify-between">
        <div className="space-y-1">
          <Skeleton className="h-8 w-40" />
          <Skeleton className="h-4 w-56" />
        </div>
        <Skeleton className="h-10 w-40" />
      </div>

      {/* Search and filters */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <Skeleton className="h-10 w-full sm:w-80" />
        <div className="flex gap-2">
          <Skeleton className="h-10 w-24" />
          <Skeleton className="h-10 w-10" />
          <Skeleton className="h-10 w-10" />
        </div>
      </div>

      {/* Applications grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <SkeletonApplicationCard />
        <SkeletonApplicationCard />
        <SkeletonApplicationCard />
        <SkeletonApplicationCard />
        <SkeletonApplicationCard />
        <SkeletonApplicationCard />
      </div>
    </div>
  );
}
