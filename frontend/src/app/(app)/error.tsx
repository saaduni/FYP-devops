"use client";

import { useEffect } from "react";
import { AlertTriangle, RefreshCw, Home } from "lucide-react";
import { Button } from "@/components/ui/button";
import Link from "next/link";

/**
 * Error boundary for the main app routes.
 * Displays a fallback UI with retry button when an error occurs.
 * 
 * Requirements: 14.4 - WHEN a component crashes, THE Error_Boundary SHALL display 
 * a fallback UI with retry button
 */
export default function AppError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    // Log the error to an error reporting service
    console.error("App error:", error);
  }, [error]);

  return (
    <div 
      className="flex min-h-[60vh] flex-col items-center justify-center p-8"
      role="alert"
      aria-live="assertive"
    >
      <div className="max-w-md text-center">
        {/* Error icon */}
        <div className="mx-auto mb-6 flex h-16 w-16 items-center justify-center rounded-full bg-[var(--status-error-bg)]">
          <AlertTriangle className="h-8 w-8 text-[var(--status-error)]" aria-hidden="true" />
        </div>

        {/* Error message */}
        <h1 className="mb-2 text-2xl font-semibold text-[var(--text-primary)]">
          Something went wrong
        </h1>
        <p className="mb-6 text-[var(--text-secondary)]">
          An unexpected error occurred while loading this page. Please try again or return to the dashboard.
        </p>

        {/* Error details in development */}
        {process.env.NODE_ENV === "development" && (
          <details className="mb-6 text-left">
            <summary className="cursor-pointer text-sm text-[var(--text-tertiary)] hover:text-[var(--text-secondary)]">
              Error details
            </summary>
            <pre className="mt-2 overflow-auto rounded-lg bg-[var(--background-tertiary)] p-4 text-xs text-[var(--status-error)]">
              {error.message}
              {error.stack && (
                <>
                  {"\n\n"}
                  {error.stack}
                </>
              )}
              {error.digest && (
                <>
                  {"\n\nDigest: "}
                  {error.digest}
                </>
              )}
            </pre>
          </details>
        )}

        {/* Action buttons */}
        <div className="flex flex-col gap-3 sm:flex-row sm:justify-center">
          <Button
            onClick={reset}
            variant="primary"
            className="gap-2"
            aria-label="Try again"
          >
            <RefreshCw className="h-4 w-4" aria-hidden="true" />
            Try again
          </Button>
          <Button
            variant="secondary"
            asChild
          >
            <Link href="/dashboard">
              <span className="flex items-center gap-2">
                <Home className="h-4 w-4" aria-hidden="true" />
                Go to Dashboard
              </span>
            </Link>
          </Button>
        </div>
      </div>
    </div>
  );
}
