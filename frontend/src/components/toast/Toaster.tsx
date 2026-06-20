"use client";

import { Toaster as SonnerToaster } from "sonner";

/**
 * Toaster component that renders toast notifications.
 * Uses Sonner library with custom dark theme styling.
 * 
 * Requirements: 14.2 - Display toast notifications for API errors with retry option
 * 
 * @example
 * ```tsx
 * // In your root layout
 * <Toaster />
 * ```
 */
export function Toaster(): React.JSX.Element {
  return (
    <SonnerToaster
      position="bottom-right"
      toastOptions={{
        unstyled: true,
        classNames: {
          toast:
            "group flex items-start gap-3 rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] p-4 shadow-lg",
          title: "text-sm font-medium text-[var(--text-primary)]",
          description: "text-sm text-[var(--text-secondary)]",
          actionButton:
            "ml-auto shrink-0 rounded-md bg-[var(--accent-primary)] px-3 py-1.5 text-sm font-medium text-[var(--text-inverse)] hover:bg-[var(--text-primary)] transition-colors",
          cancelButton:
            "ml-2 shrink-0 rounded-md border border-[var(--border-default)] px-3 py-1.5 text-sm font-medium text-[var(--text-secondary)] hover:bg-[var(--background-hover)] transition-colors",
          closeButton:
            "absolute right-2 top-2 rounded-md p-1 text-[var(--text-tertiary)] hover:text-[var(--text-primary)] hover:bg-[var(--background-hover)] transition-colors",
          success: "border-[var(--status-success)]",
          error: "border-[var(--status-error)]",
          warning: "border-[var(--status-warning)]",
          info: "border-[var(--status-info)]",
        },
      }}
      closeButton
      richColors={false}
      expand={false}
      duration={5000}
    />
  );
}

export default Toaster;
