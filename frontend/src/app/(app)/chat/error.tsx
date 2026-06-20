"use client";

import { useEffect } from "react";
import { AlertTriangle, RefreshCw, MessageSquarePlus } from "lucide-react";
import { Button } from "@/components/ui/button";
import Link from "next/link";

/**
 * Error boundary for the chat pages.
 * Displays a fallback UI with retry button when an error occurs.
 * 
 * Requirements: 14.4 - WHEN a component crashes, THE Error_Boundary SHALL display 
 * a fallback UI with retry button
 */
export default function ChatError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("Chat error:", error);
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
          Chat connection failed
        </h2>
        <p className="mb-6 text-sm text-[var(--text-secondary)]">
          We couldn&apos;t connect to the AI assistant. Please try again or start a new conversation.
        </p>

        {process.env.NODE_ENV === "development" && error.message && (
          <p className="mb-4 rounded bg-[var(--background-tertiary)] p-3 text-xs text-[var(--status-error)]">
            {error.message}
          </p>
        )}

        <div className="flex flex-col gap-3 sm:flex-row sm:justify-center">
          <Button
            onClick={reset}
            variant="secondary"
            className="gap-2"
            aria-label="Retry connection"
          >
            <RefreshCw className="h-4 w-4" aria-hidden="true" />
            Retry
          </Button>
          <Button variant="primary" asChild>
            <Link href="/chat">
              <span className="flex items-center gap-2">
                <MessageSquarePlus className="h-4 w-4" aria-hidden="true" />
                New Chat
              </span>
            </Link>
          </Button>
        </div>
      </div>
    </div>
  );
}
