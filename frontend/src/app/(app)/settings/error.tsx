"use client";

import { useEffect } from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";

/**
 * Error boundary for the settings pages.
 * Displays a fallback UI with retry button when an error occurs.
 * 
 * Requirements: 14.4 - WHEN a component crashes, THE Error_Boundary SHALL display 
 * a fallback UI with retry button
 */
export default function SettingsError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("Settings error:", error);
  }, [error]);

  return (
    <div 
      className="flex min-h-[50vh] flex-col items-center justify-center p-8"
      role="alert"
      aria-live="assertive"
    >
      <div className="max-w-md text-center">
        <div className="mx-auto mb-6 flex h-14 w-14 items-center justify-center rounded-full bg-[var(--status-error-bg)]">
          <AlertTriangle className="h-7 w-7 text-[var(--status-error)]" aria-hidden="true" />
        </div>

        <h2 className="mb-2 text-xl font-semibold text-[var(--text-primary)]">
          Failed to load settings
        </h2>
        <p className="mb-6 text-sm text-[var(--text-secondary)]">
          We couldn&apos;t load your settings. Please try again.
        </p>

        {process.env.NODE_ENV === "development" && error.message && (
          <p className="mb-4 rounded bg-[var(--background-tertiary)] p-3 text-xs text-[var(--status-error)]">
            {error.message}
          </p>
        )}

        <Button
          onClick={reset}
          variant="secondary"
          className="gap-2"
          aria-label="Retry loading settings"
        >
          <RefreshCw className="h-4 w-4" aria-hidden="true" />
          Retry
        </Button>
      </div>
    </div>
  );
}
