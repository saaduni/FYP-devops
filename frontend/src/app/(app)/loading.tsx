import { Skeleton, SkeletonStatCard, SkeletonCard } from "@/components/ui/skeleton";

/**
 * Loading state for the main app layout.
 * Displays skeleton loaders during content loading.
 * 
 * Requirements: 14.1 - THE System SHALL display skeleton loaders during content loading
 */
export default function AppLoading() {
  return (
    <div className="space-y-6 p-6" aria-busy="true" aria-label="Loading content">
      {/* Header skeleton */}
      <div className="flex items-center justify-between">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-10 w-32" />
      </div>

      {/* Stats grid skeleton */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <SkeletonStatCard />
        <SkeletonStatCard />
        <SkeletonStatCard />
        <SkeletonStatCard />
      </div>

      {/* Content cards skeleton */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <SkeletonCard lines={5} showHeader showFooter />
        <SkeletonCard lines={5} showHeader showFooter />
      </div>
    </div>
  );
}
