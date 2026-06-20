"use client";

import { useEffect } from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";

/**
 * Error boundary for the auth pages.
 * Displays a fallback UI with retry button when an error occurs.
 * 
 * Requirements: 14.4 - WHEN a component crashes, THE Error_Boundary SHALL display 
 * a fallback UI with retry button
 */
export default function AuthError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("Auth error:", error);
  }, [error]);

  return (
    <div 
      className="flex min-h-screen items-center justify-center bg-[var(--background-primary)] p-4"
      role="alert"
      aria-live="assertive"
    >
      <div className="w-full max-w-md rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] p-8 text-center">
        <div className="mx-auto mb-6 flex h-14 w-14 items-center justify-center rounded-full bg-[var(--status-error-bg)]">
          <AlertTriangle className="h-7 w-7 text-[var(--status-error)]" aria-hidden="true" />
        </div>

        <h2 className="mb-2 text-xl font-semibold text-[var(--text-primary)]">
          Authentication error
        </h2>
        <p className="mb-6 text-sm text-[var(--text-secondary)]">
          Something went wrong with the authentication process. Please try again.
        </p>

        {process.env.NODE_ENV === "development" && error.message && (
          <p className="mb-4 rounded bg-[var(--background-tertiary)] p-3 text-xs text-[var(--status-error)]">
            {error.message}
          </p>
        )}

        <Button
          onClick={reset}
          variant="primary"
          className="w-full gap-2"
          aria-label="Try again"
        >
          <RefreshCw className="h-4 w-4" aria-hidden="true" />
          Try again
        </Button>
      </div>
    </div>
  );
}
