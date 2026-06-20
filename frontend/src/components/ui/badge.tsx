import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium transition-colors",
  {
    variants: {
      variant: {
        success:
          "bg-[var(--status-success-bg)] text-[var(--status-success)] border border-[var(--status-success)]/20",
        warning:
          "bg-[var(--status-warning-bg)] text-[var(--status-warning)] border border-[var(--status-warning)]/20",
        error:
          "bg-[var(--status-error-bg)] text-[var(--status-error)] border border-[var(--status-error)]/20",
        info:
          "bg-[var(--status-info-bg)] text-[var(--status-info)] border border-[var(--status-info)]/20",
        neutral:
          "bg-[var(--status-neutral-bg)] text-[var(--status-neutral)] border border-[var(--status-neutral)]/20",
      },
    },
    defaultVariants: {
      variant: "neutral",
    },
  }
);

/** Map variant to accessible status label */
const variantToStatusLabel: Record<string, string> = {
  success: 'Success',
  warning: 'Warning',
  error: 'Error',
  info: 'Information',
  neutral: 'Status',
};

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {
  dot?: boolean;
  /** Whether to announce status to screen readers - Requirements: 13.6 */
  announceStatus?: boolean;
}

/**
 * Status badge with colored background.
 * Optional animated dot for active states.
 * 
 * Accessibility features:
 * - Role="status" for screen reader announcements
 * - Animated dots are hidden from screen readers
 * - Status type is communicated via aria-label
 * Requirements: 13.4, 13.6
 */
const Badge = React.forwardRef<HTMLSpanElement, BadgeProps>(
  ({ className, variant, dot = false, announceStatus = false, children, ...props }, ref) => {
    const statusLabel = variant ? variantToStatusLabel[variant] : 'Status';
    
    return (
      <span
        ref={ref}
        className={cn(badgeVariants({ variant }), className)}
        role={announceStatus ? "status" : undefined}
        aria-label={announceStatus ? `${statusLabel}: ${children}` : undefined}
        {...props}
      >
        {dot && (
          <span
            className={cn(
              "h-1.5 w-1.5 rounded-full",
              variant === "success" && "bg-[var(--status-success)] animate-pulse",
              variant === "warning" && "bg-[var(--status-warning)] animate-pulse",
              variant === "error" && "bg-[var(--status-error)] animate-pulse",
              variant === "info" && "bg-[var(--status-info)] animate-pulse",
              variant === "neutral" && "bg-[var(--status-neutral)]"
            )}
            aria-hidden="true"
          />
        )}
        {children}
      </span>
    );
  }
);
Badge.displayName = "Badge";

export { Badge, badgeVariants };

// Export status type for use in other components
export type BadgeVariant = NonNullable<VariantProps<typeof badgeVariants>["variant"]>;
