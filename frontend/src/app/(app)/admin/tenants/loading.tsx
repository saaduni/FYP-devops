import { Skeleton, SkeletonCard } from "@/components/ui/skeleton";

/**
 * Loading state for the tenants management page.
 */
export default function TenantsLoading() {
  return (
    <div className="mx-auto w-full px-4 py-6 lg:px-6 lg:py-8 max-w-[var(--content-max-width)]">
      <div className="space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div className="space-y-1">
            <Skeleton className="h-8 w-32" />
            <Skeleton className="h-4 w-64" />
          </div>
          <Skeleton className="h-10 w-32" />
        </div>

        {/* Search */}
        <Skeleton className="h-10 w-full max-w-md" />

        {/* Table */}
        <SkeletonCard showHeader lines={0}>
          <div className="space-y-4 pt-4">
            {Array.from({ length: 5 }).map((_, i) => (
              <div key={i} className="flex items-center gap-4">
                <Skeleton className="h-10 w-10 rounded-lg" />
                <div className="flex-1 space-y-2">
                  <Skeleton className="h-4 w-32" />
                  <Skeleton className="h-3 w-24" />
                </div>
                <Skeleton className="h-6 w-20" />
                <Skeleton className="h-6 w-16" />
                <Skeleton className="h-8 w-20" />
              </div>
            ))}
          </div>
        </SkeletonCard>
      </div>
    </div>
  );
}
