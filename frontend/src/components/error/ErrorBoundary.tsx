"use client";

import * as React from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";

/**
 * Props for the ErrorBoundary component
 */
export interface ErrorBoundaryProps {
  children: React.ReactNode;
  /** Custom fallback component to render on error */
  fallback?: React.ReactNode;
  /** Callback when an error occurs */
  onError?: (error: Error, errorInfo: React.ErrorInfo) => void;
  /** Callback when reset/retry is triggered */
  onReset?: () => void;
}

/**
 * State for the ErrorBoundary component
 */
interface ErrorBoundaryState {
  hasError: boolean;
  error: Error | null;
}

/**
 * ErrorBoundary component that catches JavaScript errors in child components.
 * Displays a fallback UI with retry button when an error occurs.
 * 
 * Requirements: 14.4 - WHEN a component crashes, THE Error_Boundary SHALL display 
 * a fallback UI with retry button
 * 
 * @example
 * ```tsx
 * <ErrorBoundary onError={(error) => logError(error)}>
 *   <MyComponent />
 * </ErrorBoundary>
 * ```
 */
export class ErrorBoundary extends React.Component<ErrorBoundaryProps, ErrorBoundaryState> {
  constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, errorInfo: React.ErrorInfo): void {
    // Log error to console in development
    console.error("ErrorBoundary caught an error:", error, errorInfo);
    
    // Call optional error callback
    this.props.onError?.(error, errorInfo);
  }

  handleReset = (): void => {
    this.setState({ hasError: false, error: null });
    this.props.onReset?.();
  };

  render(): React.ReactNode {
    if (this.state.hasError) {
      // Render custom fallback if provided
      if (this.props.fallback) {
        return this.props.fallback;
      }

      // Default fallback UI
      return (
        <ErrorFallback
          error={this.state.error}
          onRetry={this.handleReset}
        />
      );
    }

    return this.props.children;
  }
}

/**
 * Props for the ErrorFallback component
 */
export interface ErrorFallbackProps {
  error: Error | null;
  onRetry?: () => void;
  /** Title to display */
  title?: string;
  /** Description to display */
  description?: string;
}

/**
 * Default error fallback UI component.
 * Can be used standalone or as the default fallback for ErrorBoundary.
 * 
 * Requirements: 14.4 - Display fallback UI with retry button
 */
export function ErrorFallback({
  error,
  onRetry,
  title = "Something went wrong",
  description = "An unexpected error occurred. Please try again.",
}: ErrorFallbackProps): React.JSX.Element {
  return (
    <div
      role="alert"
      aria-live="assertive"
      className="flex min-h-[200px] flex-col items-center justify-center rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] p-8 text-center"
    >
      <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-[var(--status-error-bg)]">
        <AlertTriangle className="h-6 w-6 text-[var(--status-error)]" aria-hidden="true" />
      </div>
      
      <h2 className="mb-2 text-lg font-semibold text-[var(--text-primary)]">
        {title}
      </h2>
      
      <p className="mb-4 max-w-md text-sm text-[var(--text-secondary)]">
        {description}
      </p>
      
      {error && process.env.NODE_ENV === "development" && (
        <details className="mb-4 w-full max-w-md">
          <summary className="cursor-pointer text-sm text-[var(--text-tertiary)] hover:text-[var(--text-secondary)]">
            Error details
          </summary>
          <pre className="mt-2 overflow-auto rounded bg-[var(--background-tertiary)] p-3 text-left text-xs text-[var(--status-error)]">
            {error.message}
            {error.stack && (
              <>
                {"\n\n"}
                {error.stack}
              </>
            )}
          </pre>
        </details>
      )}
      
      {onRetry && (
        <Button
          variant="secondary"
          onClick={onRetry}
          className="gap-2"
          aria-label="Retry loading the content"
        >
          <RefreshCw className="h-4 w-4" aria-hidden="true" />
          Try again
        </Button>
      )}
    </div>
  );
}

/**
 * Compact error fallback for inline errors.
 * Useful for smaller components or list items.
 */
export interface CompactErrorFallbackProps {
  message?: string;
  onRetry?: () => void;
}

export function CompactErrorFallback({
  message = "Failed to load",
  onRetry,
}: CompactErrorFallbackProps): React.JSX.Element {
  return (
    <div
      role="alert"
      className="flex items-center gap-3 rounded-md border border-[var(--status-error)] bg-[var(--status-error-bg)] px-4 py-3"
    >
      <AlertTriangle className="h-4 w-4 shrink-0 text-[var(--status-error)]" aria-hidden="true" />
      <span className="flex-1 text-sm text-[var(--text-primary)]">{message}</span>
      {onRetry && (
        <button
          onClick={onRetry}
          className="text-sm font-medium text-[var(--status-error)] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-blue)]"
          aria-label="Retry"
        >
          Retry
        </button>
      )}
    </div>
  );
}

export default ErrorBoundary;
