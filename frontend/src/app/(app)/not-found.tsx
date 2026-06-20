import Link from "next/link";
import { FileQuestion, Home, Search } from "lucide-react";
import { Button } from "@/components/ui/button";

/**
 * 404 Not Found page for the app route group.
 * Displays within the app layout with navigation available.
 * 
 * Requirements: All - Custom 404 page for better user experience
 */
export default function AppNotFound() {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center p-8">
      <div className="max-w-md text-center">
        {/* 404 Icon */}
        <div className="mx-auto mb-6 flex h-16 w-16 items-center justify-center rounded-full bg-[var(--background-tertiary)]">
          <FileQuestion className="h-8 w-8 text-[var(--text-tertiary)]" aria-hidden="true" />
        </div>

        {/* Error code */}
        <p className="mb-2 text-sm font-medium uppercase tracking-wider text-[var(--text-tertiary)]">
          404
        </p>

        {/* Title */}
        <h1 className="mb-3 text-2xl font-semibold text-[var(--text-primary)]">
          Page not found
        </h1>

        {/* Description */}
        <p className="mb-6 text-sm text-[var(--text-secondary)]">
          We couldn&apos;t find what you&apos;re looking for. The resource may have been moved or deleted.
        </p>

        {/* Action buttons */}
        <div className="flex flex-col gap-3 sm:flex-row sm:justify-center">
          <Button variant="primary" asChild>
            <Link href="/dashboard">
              <span className="flex items-center gap-2">
                <Home className="h-4 w-4" aria-hidden="true" />
                Dashboard
              </span>
            </Link>
          </Button>
          <Button variant="secondary" asChild>
            <Link href="/applications">
              <span className="flex items-center gap-2">
                <Search className="h-4 w-4" aria-hidden="true" />
                Browse Apps
              </span>
            </Link>
          </Button>
        </div>
      </div>
    </div>
  );
}
