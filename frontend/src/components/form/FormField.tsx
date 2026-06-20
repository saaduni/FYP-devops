"use client";

import * as React from "react";
import { cn } from "@/lib/utils";
import { AlertCircle, CheckCircle } from "lucide-react";

/**
 * Props for FormField component
 */
export interface FormFieldProps {
  /** Field label */
  label?: string;
  /** Field description/help text */
  description?: string;
  /** Error message */
  error?: string;
  /** Success message */
  success?: string;
  /** Whether the field is required */
  required?: boolean;
  /** Children (input element) */
  children: React.ReactNode;
  /** Additional class names */
  className?: string;
  /** HTML ID for the field */
  htmlFor?: string;
}

/**
 * FormField component that wraps form inputs with label, description, and validation messages.
 * 
 * Requirements: 14.3 - Show inline validation errors on forms
 * 
 * @example
 * ```tsx
 * <FormField
 *   label="Email"
 *   error={errors.email}
 *   required
 * >
 *   <Input type="email" {...register("email")} />
 * </FormField>
 * ```
 */
export function FormField({
  label,
  description,
  error,
  success,
  required,
  children,
  className,
  htmlFor,
}: FormFieldProps): React.JSX.Element {
  const generatedId = React.useId();
  const fieldId = htmlFor || generatedId;
  const descriptionId = `${fieldId}-description`;
  const errorId = `${fieldId}-error`;
  const successId = `${fieldId}-success`;

  return (
    <div className={cn("space-y-2", className)}>
      {label && (
        <label
          htmlFor={fieldId}
          className="block text-sm font-medium text-[var(--text-secondary)]"
        >
          {label}
          {required && (
            <span className="ml-1 text-[var(--status-error)]" aria-hidden="true">
              *
            </span>
          )}
        </label>
      )}
      
      {description && !error && (
        <p
          id={descriptionId}
          className="text-sm text-[var(--text-tertiary)]"
        >
          {description}
        </p>
      )}
      
      {/* Clone children to inject aria attributes */}
      {React.Children.map(children, (child) => {
        if (React.isValidElement(child)) {
          return React.cloneElement(child as React.ReactElement<Record<string, unknown>>, {
            id: fieldId,
            "aria-invalid": error ? "true" : undefined,
            "aria-describedby": cn(
              description && !error ? descriptionId : undefined,
              error ? errorId : undefined,
              success ? successId : undefined
            ) || undefined,
          });
        }
        return child;
      })}
      
      {error && (
        <FormMessage type="error" id={errorId}>
          {error}
        </FormMessage>
      )}
      
      {success && !error && (
        <FormMessage type="success" id={successId}>
          {success}
        </FormMessage>
      )}
    </div>
  );
}

/**
 * Props for FormMessage component
 */
export interface FormMessageProps {
  /** Message type */
  type: "error" | "success" | "warning" | "info";
  /** Message content */
  children: React.ReactNode;
  /** HTML ID for accessibility */
  id?: string;
  /** Additional class names */
  className?: string;
}

/**
 * FormMessage component for displaying validation messages.
 * 
 * Requirements: 14.3 - Show inline validation errors on forms
 */
export function FormMessage({
  type,
  children,
  id,
  className,
}: FormMessageProps): React.JSX.Element {
  const icons = {
    error: AlertCircle,
    success: CheckCircle,
    warning: AlertCircle,
    info: AlertCircle,
  };

  const colors = {
    error: "text-[var(--status-error)]",
    success: "text-[var(--status-success)]",
    warning: "text-[var(--status-warning)]",
    info: "text-[var(--status-info)]",
  };

  const Icon = icons[type];

  return (
    <p
      id={id}
      role={type === "error" ? "alert" : "status"}
      aria-live={type === "error" ? "assertive" : "polite"}
      className={cn(
        "flex items-center gap-1.5 text-sm",
        colors[type],
        className
      )}
    >
      <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
      <span>{children}</span>
    </p>
  );
}

/**
 * Props for FormErrors component
 */
export interface FormErrorsProps {
  /** Object containing field errors */
  errors: Record<string, string | undefined>;
  /** Additional class names */
  className?: string;
}

/**
 * FormErrors component for displaying multiple form errors in a summary.
 * Useful for displaying server-side validation errors.
 * 
 * Requirements: 14.3 - Show inline validation errors on forms
 */
export function FormErrors({
  errors,
  className,
}: FormErrorsProps): React.JSX.Element | null {
  const errorEntries = Object.entries(errors).filter(([, value]) => value);

  if (errorEntries.length === 0) {
    return null;
  }

  return (
    <div
      role="alert"
      aria-live="assertive"
      className={cn(
        "rounded-lg border border-[var(--status-error)] bg-[var(--status-error-bg)] p-4",
        className
      )}
    >
      <div className="flex items-start gap-3">
        <AlertCircle
          className="h-5 w-5 shrink-0 text-[var(--status-error)]"
          aria-hidden="true"
        />
        <div className="space-y-1">
          <p className="font-medium text-[var(--text-primary)]">
            Please fix the following errors:
          </p>
          <ul className="list-inside list-disc space-y-1 text-sm text-[var(--text-secondary)]">
            {errorEntries.map(([field, message]) => (
              <li key={field}>{message}</li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}

export default FormField;
