import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";
import { Loader2 } from "lucide-react";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        primary:
          "bg-[var(--accent-primary)] text-[var(--text-inverse)] hover:opacity-90 focus-visible:ring-[var(--accent-primary)]",
        secondary:
          "border border-[var(--border-default)] bg-transparent text-[var(--text-primary)] hover:bg-[var(--background-hover)] hover:border-[var(--border-hover)] focus-visible:ring-[var(--border-hover)]",
        ghost:
          "bg-transparent text-[var(--text-primary)] hover:bg-[var(--background-hover)] focus-visible:ring-[var(--border-hover)]",
        danger:
          "bg-[var(--status-error)] text-white hover:bg-red-600 focus-visible:ring-[var(--status-error)]",
      },
      size: {
        sm: "h-8 px-3 text-xs",
        md: "h-10 px-4 text-sm",
        lg: "h-12 px-6 text-base",
        icon: "h-10 w-10",
      },
    },
    defaultVariants: {
      variant: "primary",
      size: "md",
    },
  }
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
  loading?: boolean;
  /** Accessible label for icon-only buttons - Requirements: 13.4 */
  'aria-label'?: string;
}

/**
 * Button component with Vercel-inspired styling.
 * - Primary: White background, black text
 * - Secondary: Transparent with border
 * - Ghost: No border, subtle hover
 * - Danger: Red accent for destructive actions
 * 
 * Accessibility features:
 * - Proper focus indicators
 * - Loading state announced to screen readers
 * - Disabled state properly communicated
 * Requirements: 13.4, 14.5, 15.4
 */
const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  (
    { className, variant, size, asChild = false, loading = false, disabled, children, 'aria-label': ariaLabel, ...props },
    ref
  ) => {
    // When asChild is true, use Slot but don't add loading spinner
    // The child component should handle its own loading state
    if (asChild) {
      return (
        <Slot
          className={cn(buttonVariants({ variant, size, className }))}
          ref={ref}
          {...props}
        >
          {children}
        </Slot>
      );
    }
    
    return (
      <button
        className={cn(buttonVariants({ variant, size, className }))}
        ref={ref}
        disabled={disabled || loading}
        aria-disabled={disabled || loading}
        aria-busy={loading}
        aria-label={ariaLabel}
        {...props}
      >
        {loading && <Loader2 className="animate-spin" aria-hidden="true" />}
        {loading && <span className="sr-only">Loading</span>}
        {children}
      </button>
    );
  }
);
Button.displayName = "Button";

export { Button, buttonVariants };
