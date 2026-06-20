import { Skeleton, SkeletonInput, SkeletonCard } from "@/components/ui/skeleton";

/**
 * Loading state for the settings pages.
 * Displays skeleton loaders matching settings layout.
 * 
 * Requirements: 14.1 - THE System SHALL display skeleton loaders during content loading
 */
export default function SettingsLoading() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading settings">
      {/* Page header */}
      <div className="space-y-1">
        <Skeleton className="h-8 w-32" />
        <Skeleton className="h-4 w-64" />
      </div>

      {/* Settings form */}
      <SkeletonCard showHeader={false} lines={0}>
        <div className="space-y-6 p-2">
          {/* Avatar section */}
          <div className="flex items-center gap-4">
            <Skeleton className="h-20 w-20 rounded-full" />
            <div className="space-y-2">
              <Skeleton className="h-4 w-32" />
              <Skeleton className="h-9 w-28" />
            </div>
          </div>

          {/* Form fields */}
          <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
            <SkeletonInput />
            <SkeletonInput />
            <SkeletonInput />
            <SkeletonInput />
          </div>

          {/* Bio field */}
          <div className="space-y-2">
            <Skeleton className="h-4 w-16" />
            <Skeleton className="h-24 w-full" />
          </div>

          {/* Submit button */}
          <div className="flex justify-end">
            <Skeleton className="h-10 w-32" />
          </div>
        </div>
      </SkeletonCard>
    </div>
  );
}
