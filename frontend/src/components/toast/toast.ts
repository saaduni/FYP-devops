import { toast as sonnerToast } from "sonner";
import { CheckCircle, XCircle, AlertTriangle, Info } from "lucide-react";
import { createElement } from "react";

/**
 * Toast notification options
 */
export interface ToastOptions {
  /** Toast description */
  description?: string;
  /** Duration in milliseconds */
  duration?: number;
  /** Action button configuration */
  action?: {
    label: string;
    onClick: () => void;
  };
  /** Toast ID for programmatic control */
  id?: string | number;
}

/**
 * Toast notification utilities with retry support.
 * 
 * Requirements: 14.2 - Display toast notifications for API errors with retry option
 * 
 * @example
 * ```tsx
 * // Success toast
 * toast.success("Deployment started successfully");
 * 
 * // Error toast with retry
 * toast.error("Failed to fetch data", {
 *   action: {
 *     label: "Retry",
 *     onClick: () => refetch(),
 *   },
 * });
 * ```
 */
export const toast = {
  /**
   * Show a success toast notification
   */
  success: (message: string, options?: ToastOptions) => {
    return sonnerToast.success(message, {
      description: options?.description,
      duration: options?.duration,
      id: options?.id,
      icon: createElement(CheckCircle, {
        className: "h-5 w-5 text-[var(--status-success)]",
        "aria-hidden": "true",
      }),
      action: options?.action
        ? {
            label: options.action.label,
            onClick: options.action.onClick,
          }
        : undefined,
    });
  },

  /**
   * Show an error toast notification
   */
  error: (message: string, options?: ToastOptions) => {
    return sonnerToast.error(message, {
      description: options?.description,
      duration: options?.action ? 10000 : (options?.duration ?? 5000), // Longer duration if retry action
      id: options?.id,
      icon: createElement(XCircle, {
        className: "h-5 w-5 text-[var(--status-error)]",
        "aria-hidden": "true",
      }),
      action: options?.action
        ? {
            label: options.action.label,
            onClick: options.action.onClick,
          }
        : undefined,
    });
  },

  /**
   * Show a warning toast notification
   */
  warning: (message: string, options?: ToastOptions) => {
    return sonnerToast.warning(message, {
      description: options?.description,
      duration: options?.duration,
      id: options?.id,
      icon: createElement(AlertTriangle, {
        className: "h-5 w-5 text-[var(--status-warning)]",
        "aria-hidden": "true",
      }),
      action: options?.action
        ? {
            label: options.action.label,
            onClick: options.action.onClick,
          }
        : undefined,
    });
  },

  /**
   * Show an info toast notification
   */
  info: (message: string, options?: ToastOptions) => {
    return sonnerToast.info(message, {
      description: options?.description,
      duration: options?.duration,
      id: options?.id,
      icon: createElement(Info, {
        className: "h-5 w-5 text-[var(--status-info)]",
        "aria-hidden": "true",
      }),
      action: options?.action
        ? {
            label: options.action.label,
            onClick: options.action.onClick,
          }
        : undefined,
    });
  },

  /**
   * Show a loading toast notification
   * Returns a promise that resolves when the toast is dismissed
   */
  loading: (message: string, options?: Omit<ToastOptions, "action">) => {
    return sonnerToast.loading(message, {
      description: options?.description,
      duration: options?.duration,
      id: options?.id,
    });
  },

  /**
   * Show a promise toast that updates based on promise state
   */
  promise: <T>(
    promise: Promise<T>,
    messages: {
      loading: string;
      success: string | ((data: T) => string);
      error: string | ((error: unknown) => string);
    }
  ) => {
    return sonnerToast.promise(promise, messages);
  },

  /**
   * Dismiss a specific toast or all toasts
   */
  dismiss: (toastId?: string | number) => {
    return sonnerToast.dismiss(toastId);
  },

  /**
   * Show a custom toast
   */
  custom: (message: string, options?: ToastOptions) => {
    return sonnerToast(message, {
      description: options?.description,
      duration: options?.duration,
      id: options?.id,
      action: options?.action
        ? {
            label: options.action.label,
            onClick: options.action.onClick,
          }
        : undefined,
    });
  },
};

/**
 * Helper function to show API error toast with retry option
 * 
 * @example
 * ```tsx
 * try {
 *   await fetchData();
 * } catch (error) {
 *   showApiError(error, () => fetchData());
 * }
 * ```
 */
export function showApiError(
  error: unknown,
  onRetry?: () => void,
  customMessage?: string
): string | number {
  const message = customMessage || getErrorMessage(error);
  
  return toast.error(message, {
    action: onRetry
      ? {
          label: "Retry",
          onClick: onRetry,
        }
      : undefined,
  });
}

/**
 * Extract error message from various error types
 */
function getErrorMessage(error: unknown): string {
  if (error instanceof Error) {
    return error.message;
  }
  if (typeof error === "string") {
    return error;
  }
  if (error && typeof error === "object" && "message" in error) {
    return String(error.message);
  }
  return "An unexpected error occurred";
}

export default toast;
