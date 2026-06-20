import { Skeleton, SkeletonDeploymentCard } from "@/components/ui/skeleton";

/**
 * Loading state for the deployments list page.
 * Displays skeleton loaders matching deployments layout.
 * 
 * Requirements: 14.1 - THE System SHALL display skeleton loaders during content loading
 */
export default function DeploymentsLoading() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading deployments">
      {/* Page header */}
      <div className="flex items-center justify-between">
        <div className="space-y-1">
          <Skeleton className="h-8 w-40" />
          <Skeleton className="h-4 w-64" />
        </div>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap gap-3">
        <Skeleton className="h-10 w-40" />
        <Skeleton className="h-10 w-36" />
        <Skeleton className="h-10 w-32" />
        <Skeleton className="h-10 w-44" />
      </div>

      {/* Deployments list */}
      <div className="space-y-4">
        <SkeletonDeploymentCard />
        <SkeletonDeploymentCard />
        <SkeletonDeploymentCard />
        <SkeletonDeploymentCard />
        <SkeletonDeploymentCard />
      </div>

      {/* Pagination */}
      <div className="flex items-center justify-between">
        <Skeleton className="h-4 w-32" />
        <div className="flex gap-2">
          <Skeleton className="h-10 w-10" />
          <Skeleton className="h-10 w-10" />
          <Skeleton className="h-10 w-10" />
          <Skeleton className="h-10 w-10" />
        </div>
      </div>
    </div>
  );
}
