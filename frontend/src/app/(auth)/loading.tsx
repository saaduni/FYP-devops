import { Skeleton } from "@/components/ui/skeleton";

/**
 * Loading state for the auth pages.
 * Displays skeleton loaders matching auth form layout.
 * 
 * Requirements: 14.1 - THE System SHALL display skeleton loaders during content loading
 */
export default function AuthLoading() {
  return (
    <div 
      className="flex min-h-screen items-center justify-center bg-[var(--background-primary)] p-4"
      aria-busy="true" 
      aria-label="Loading authentication"
    >
      <div className="w-full max-w-md space-y-6 rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] p-8">
        {/* Logo */}
        <div className="flex justify-center">
          <Skeleton className="h-10 w-10 rounded-lg" />
        </div>

        {/* Title */}
        <div className="space-y-2 text-center">
          <Skeleton className="mx-auto h-7 w-40" />
          <Skeleton className="mx-auto h-4 w-56" />
        </div>

        {/* Form fields */}
        <div className="space-y-4">
          <div className="space-y-2">
            <Skeleton className="h-4 w-16" />
            <Skeleton className="h-10 w-full" />
          </div>
          <div className="space-y-2">
            <Skeleton className="h-4 w-20" />
            <Skeleton className="h-10 w-full" />
          </div>
        </div>

        {/* Submit button */}
        <Skeleton className="h-10 w-full" />

        {/* Divider */}
        <div className="flex items-center gap-4">
          <Skeleton className="h-px flex-1" />
          <Skeleton className="h-4 w-8" />
          <Skeleton className="h-px flex-1" />
        </div>

        {/* OAuth button */}
        <Skeleton className="h-10 w-full" />

        {/* Footer link */}
        <div className="flex justify-center">
          <Skeleton className="h-4 w-48" />
        </div>
      </div>
    </div>
  );
}
