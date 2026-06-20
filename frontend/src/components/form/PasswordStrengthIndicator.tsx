"use client";

import * as React from "react";
import { cn } from "@/lib/utils";
import { calculatePasswordStrengthScore } from "@/lib/validation";

/**
 * Props for PasswordStrengthIndicator component
 */
export interface PasswordStrengthIndicatorProps {
  /** Password to evaluate */
  password: string;
  /** Additional class names */
  className?: string;
  /** Show detailed requirements */
  showRequirements?: boolean;
}

/**
 * Password strength indicator with visual feedback.
 * Shows strength bar and optional requirements checklist.
 * 
 * Requirements: 2.2 - Display real-time password strength indicator
 * Requirements: 14.3 - Show inline validation errors on forms
 * 
 * @example
 * ```tsx
 * <PasswordStrengthIndicator password={password} showRequirements />
 * ```
 */
export function PasswordStrengthIndicator({
  password,
  className,
  showRequirements = false,
}: PasswordStrengthIndicatorProps): React.JSX.Element {
  const score = calculatePasswordStrengthScore(password);
  
  const strengthLabels = ["Very Weak", "Weak", "Fair", "Good", "Strong"];
  const strengthColors = [
    "bg-[var(--status-error)]",
    "bg-[var(--status-error)]",
    "bg-[var(--status-warning)]",
    "bg-[var(--status-info)]",
    "bg-[var(--status-success)]",
  ];
  
  const strengthLabel = password.length === 0 ? "" : strengthLabels[Math.min(score, 4)];
  const strengthColor = password.length === 0 ? "bg-[var(--border-default)]" : strengthColors[Math.min(score, 4)];

  const requirements = [
    { label: "At least 8 characters", met: password.length >= 8 },
    { label: "Contains uppercase letter", met: /[A-Z]/.test(password) },
    { label: "Contains lowercase letter", met: /[a-z]/.test(password) },
    { label: "Contains number", met: /[0-9]/.test(password) },
    { label: "Contains special character", met: /[^A-Za-z0-9]/.test(password) },
  ];

  return (
    <div className={cn("space-y-2", className)}>
      {/* Strength bar */}
      <div className="space-y-1">
        <div className="flex gap-1">
          {[0, 1, 2, 3, 4].map((index) => (
            <div
              key={index}
              className={cn(
                "h-1 flex-1 rounded-full transition-colors",
                index < score ? strengthColor : "bg-[var(--border-default)]"
              )}
              aria-hidden="true"
            />
          ))}
        </div>
        {strengthLabel && (
          <p
            className={cn(
              "text-xs",
              score <= 1 ? "text-[var(--status-error)]" :
              score === 2 ? "text-[var(--status-warning)]" :
              score === 3 ? "text-[var(--status-info)]" :
              "text-[var(--status-success)]"
            )}
            aria-live="polite"
          >
            Password strength: {strengthLabel}
          </p>
        )}
      </div>

      {/* Requirements checklist */}
      {showRequirements && password.length > 0 && (
        <ul className="space-y-1 text-xs" aria-label="Password requirements">
          {requirements.map((req) => (
            <li
              key={req.label}
              className={cn(
                "flex items-center gap-2",
                req.met ? "text-[var(--status-success)]" : "text-[var(--text-tertiary)]"
              )}
            >
              <span
                className={cn(
                  "flex h-4 w-4 items-center justify-center rounded-full text-[10px]",
                  req.met
                    ? "bg-[var(--status-success-bg)] text-[var(--status-success)]"
                    : "bg-[var(--background-tertiary)] text-[var(--text-tertiary)]"
                )}
                aria-hidden="true"
              >
                {req.met ? "✓" : "○"}
              </span>
              <span>{req.label}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default PasswordStrengthIndicator;
