import Link from "next/link";
import { FileQuestion, Home, ArrowLeft } from "lucide-react";
import { Button } from "@/components/ui/button";

/**
 * Global 404 Not Found page.
 * Displays a user-friendly message when a page is not found.
 * 
 * Requirements: All - Custom 404 page for better user experience
 */
export default function NotFound() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[var(--background-primary)] p-4">
      <div className="max-w-md text-center">
        {/* 404 Icon */}
        <div className="mx-auto mb-6 flex h-20 w-20 items-center justify-center rounded-full bg-[var(--background-tertiary)]">
          <FileQuestion className="h-10 w-10 text-[var(--text-tertiary)]" aria-hidden="true" />
        </div>

        {/* Error code */}
        <p className="mb-2 text-sm font-medium uppercase tracking-wider text-[var(--text-tertiary)]">
          Error 404
        </p>

        {/* Title */}
        <h1 className="mb-4 text-3xl font-bold text-[var(--text-primary)]">
          Page not found
        </h1>

        {/* Description */}
        <p className="mb-8 text-[var(--text-secondary)]">
          The page you&apos;re looking for doesn&apos;t exist or has been moved. 
          Check the URL or navigate back to the dashboard.
        </p>

        {/* Action buttons */}
        <div className="flex flex-col gap-3 sm:flex-row sm:justify-center">
          <Button variant="primary" asChild>
            <Link href="/dashboard">
              <span className="flex items-center gap-2">
                <Home className="h-4 w-4" aria-hidden="true" />
                Go to Dashboard
              </span>
            </Link>
          </Button>
          <Button variant="secondary" asChild>
            <Link href="javascript:history.back()">
              <span className="flex items-center gap-2">
                <ArrowLeft className="h-4 w-4" aria-hidden="true" />
                Go Back
              </span>
            </Link>
          </Button>
        </div>

        {/* Help text */}
        <p className="mt-8 text-sm text-[var(--text-tertiary)]">
          Need help?{" "}
          <Link 
            href="/chat" 
            className="text-[var(--accent-blue)] hover:underline"
          >
            Chat with our AI assistant
          </Link>
        </p>
      </div>
    </div>
  );
}
