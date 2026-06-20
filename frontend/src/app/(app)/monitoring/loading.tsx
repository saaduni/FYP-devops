import { Skeleton, SkeletonChart, SkeletonCard } from "@/components/ui/skeleton";

/**
 * Loading state for the monitoring dashboard page.
 * Displays skeleton loaders matching monitoring layout.
 * 
 * Requirements: 14.1 - THE System SHALL display skeleton loaders during content loading
 */
export default function MonitoringLoading() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading monitoring dashboard">
      {/* Page header */}
      <div className="flex items-center justify-between">
        <div className="space-y-1">
          <Skeleton className="h-8 w-48" />
          <Skeleton className="h-4 w-72" />
        </div>
        <div className="flex gap-3">
          <Skeleton className="h-10 w-40" />
          <Skeleton className="h-10 w-32" />
        </div>
      </div>

      {/* Environment tabs */}
      <div className="flex gap-2 border-b border-[var(--border-default)] pb-2">
        <Skeleton className="h-9 w-24" />
        <Skeleton className="h-9 w-24" />
        <Skeleton className="h-9 w-24" />
      </div>

      {/* Metrics grid */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <SkeletonChart height={200} />
        <SkeletonChart height={200} />
        <SkeletonChart height={200} />
        <SkeletonChart height={200} />
      </div>

      {/* Cost and health section */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Cost breakdown */}
        <div className="lg:col-span-2">
          <SkeletonCard showHeader lines={0}>
            <div className="flex items-center gap-8 pt-4">
              <Skeleton className="h-40 w-40 rounded-full" />
              <div className="flex-1 space-y-3">
                {Array.from({ length: 5 }).map((_, i) => (
                  <div key={i} className="flex items-center gap-3">
                    <Skeleton className="h-3 w-3 rounded-full" />
                    <Skeleton className="h-4 flex-1" />
                    <Skeleton className="h-4 w-16" />
                  </div>
                ))}
              </div>
            </div>
          </SkeletonCard>
        </div>

        {/* Health indicators */}
        <SkeletonCard showHeader lines={6} />
      </div>

      {/* AI Recommendations */}
      <SkeletonCard showHeader showFooter lines={4} />
    </div>
  );
}
