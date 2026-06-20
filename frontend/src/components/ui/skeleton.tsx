import * as React from "react";
import { cn } from "@/lib/utils";

/**
 * Base Skeleton component with shimmer animation.
 * Used as building block for more complex skeleton loaders.
 * 
 * Requirements: 14.1 - Display skeleton loaders during content loading
 */
export interface SkeletonProps extends React.HTMLAttributes<HTMLDivElement> {
  /** Whether to show the shimmer animation */
  animate?: boolean;
}

const Skeleton = React.forwardRef<HTMLDivElement, SkeletonProps>(
  ({ className, animate = true, ...props }, ref) => (
    <div
      ref={ref}
      className={cn(
        "rounded-md bg-[var(--background-tertiary)]",
        animate && "animate-pulse",
        className
      )}
      aria-hidden="true"
      {...props}
    />
  )
);
Skeleton.displayName = "Skeleton";

/**
 * Skeleton for card components.
 * Mimics the structure of a typical card with header and content.
 */
export interface SkeletonCardProps extends React.HTMLAttributes<HTMLDivElement> {
  /** Show header section */
  showHeader?: boolean;
  /** Show footer section */
  showFooter?: boolean;
  /** Number of content lines */
  lines?: number;
}

const SkeletonCard = React.forwardRef<HTMLDivElement, SkeletonCardProps>(
  ({ className, showHeader = true, showFooter = false, lines = 3, ...props }, ref) => (
    <div
      ref={ref}
      className={cn(
        "rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] p-4",
        className
      )}
      aria-hidden="true"
      {...props}
    >
      {showHeader && (
        <div className="mb-4 space-y-2">
          <Skeleton className="h-5 w-1/3" />
          <Skeleton className="h-4 w-1/2" />
        </div>
      )}
      <div className="space-y-2">
        {Array.from({ length: lines }).map((_, i) => (
          <Skeleton
            key={i}
            className="h-4"
            style={{ width: `${Math.max(40, 100 - i * 15)}%` }}
          />
        ))}
      </div>
      {showFooter && (
        <div className="mt-4 flex gap-2">
          <Skeleton className="h-8 w-20" />
          <Skeleton className="h-8 w-20" />
        </div>
      )}
    </div>
  )
);
SkeletonCard.displayName = "SkeletonCard";

/**
 * Skeleton for stat cards on dashboard.
 * Shows placeholder for title, value, and trend indicator.
 */
const SkeletonStatCard = React.forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement>>(
  ({ className, ...props }, ref) => (
    <div
      ref={ref}
      className={cn(
        "rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] p-4",
        className
      )}
      aria-hidden="true"
      {...props}
    >
      <div className="flex items-center justify-between">
        <Skeleton className="h-4 w-24" />
        <Skeleton className="h-8 w-8 rounded-full" />
      </div>
      <Skeleton className="mt-3 h-8 w-20" />
      <Skeleton className="mt-2 h-3 w-16" />
    </div>
  )
);
SkeletonStatCard.displayName = "SkeletonStatCard";

/**
 * Skeleton for table rows.
 * Configurable number of columns and rows.
 */
export interface SkeletonTableProps extends React.HTMLAttributes<HTMLDivElement> {
  /** Number of rows to display */
  rows?: number;
  /** Number of columns per row */
  columns?: number;
  /** Show table header */
  showHeader?: boolean;
}

const SkeletonTable = React.forwardRef<HTMLDivElement, SkeletonTableProps>(
  ({ className, rows = 5, columns = 4, showHeader = true, ...props }, ref) => (
    <div
      ref={ref}
      className={cn(
        "rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] overflow-hidden",
        className
      )}
      aria-hidden="true"
      {...props}
    >
      {showHeader && (
        <div className="flex gap-4 border-b border-[var(--border-default)] bg-[var(--background-tertiary)] p-4">
          {Array.from({ length: columns }).map((_, i) => (
            <Skeleton key={i} className="h-4 flex-1" />
          ))}
        </div>
      )}
      <div className="divide-y divide-[var(--border-subtle)]">
        {Array.from({ length: rows }).map((_, rowIndex) => (
          <div key={rowIndex} className="flex gap-4 p-4">
            {Array.from({ length: columns }).map((_, colIndex) => (
              <Skeleton
                key={colIndex}
                className="h-4 flex-1"
                style={{ width: colIndex === 0 ? "30%" : "auto" }}
              />
            ))}
          </div>
        ))}
      </div>
    </div>
  )
);
SkeletonTable.displayName = "SkeletonTable";

/**
 * Skeleton for chart components.
 * Shows placeholder for chart area with axis indicators.
 */
export interface SkeletonChartProps extends React.HTMLAttributes<HTMLDivElement> {
  /** Height of the chart area */
  height?: number;
  /** Show axis labels */
  showAxis?: boolean;
}

const SkeletonChart = React.forwardRef<HTMLDivElement, SkeletonChartProps>(
  ({ className, height = 200, showAxis = true, ...props }, ref) => (
    <div
      ref={ref}
      className={cn(
        "rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] p-4",
        className
      )}
      aria-hidden="true"
      {...props}
    >
      <div className="mb-4 flex items-center justify-between">
        <Skeleton className="h-5 w-32" />
        <Skeleton className="h-8 w-24" />
      </div>
      <div className="flex gap-4">
        {showAxis && (
          <div className="flex flex-col justify-between py-2">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-3 w-8" />
            ))}
          </div>
        )}
        <div className="flex-1">
          <Skeleton className="w-full" style={{ height }} />
          {showAxis && (
            <div className="mt-2 flex justify-between">
              {Array.from({ length: 6 }).map((_, i) => (
                <Skeleton key={i} className="h-3 w-10" />
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
);
SkeletonChart.displayName = "SkeletonChart";

/**
 * Skeleton for list items.
 * Shows avatar, title, and description placeholders.
 */
export interface SkeletonListItemProps extends React.HTMLAttributes<HTMLDivElement> {
  /** Show avatar/icon placeholder */
  showAvatar?: boolean;
  /** Show action buttons */
  showActions?: boolean;
}

const SkeletonListItem = React.forwardRef<HTMLDivElement, SkeletonListItemProps>(
  ({ className, showAvatar = true, showActions = false, ...props }, ref) => (
    <div
      ref={ref}
      className={cn("flex items-center gap-4 p-4", className)}
      aria-hidden="true"
      {...props}
    >
      {showAvatar && <Skeleton className="h-10 w-10 rounded-full shrink-0" />}
      <div className="flex-1 space-y-2">
        <Skeleton className="h-4 w-1/3" />
        <Skeleton className="h-3 w-2/3" />
      </div>
      {showActions && (
        <div className="flex gap-2">
          <Skeleton className="h-8 w-8" />
          <Skeleton className="h-8 w-8" />
        </div>
      )}
    </div>
  )
);
SkeletonListItem.displayName = "SkeletonListItem";

/**
 * Skeleton for text content.
 * Shows multiple lines of varying widths.
 */
export interface SkeletonTextProps extends React.HTMLAttributes<HTMLDivElement> {
  /** Number of lines */
  lines?: number;
}

const SkeletonText = React.forwardRef<HTMLDivElement, SkeletonTextProps>(
  ({ className, lines = 3, ...props }, ref) => (
    <div
      ref={ref}
      className={cn("space-y-2", className)}
      aria-hidden="true"
      {...props}
    >
      {Array.from({ length: lines }).map((_, i) => (
        <Skeleton
          key={i}
          className="h-4"
          style={{ width: i === lines - 1 ? "60%" : "100%" }}
        />
      ))}
    </div>
  )
);
SkeletonText.displayName = "SkeletonText";

/**
 * Skeleton for form inputs.
 * Shows label and input field placeholders.
 */
const SkeletonInput = React.forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement>>(
  ({ className, ...props }, ref) => (
    <div
      ref={ref}
      className={cn("space-y-2", className)}
      aria-hidden="true"
      {...props}
    >
      <Skeleton className="h-4 w-20" />
      <Skeleton className="h-10 w-full" />
    </div>
  )
);
SkeletonInput.displayName = "SkeletonInput";

/**
 * Skeleton for deployment cards.
 * Matches the structure of DeploymentCard component.
 */
const SkeletonDeploymentCard = React.forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement>>(
  ({ className, ...props }, ref) => (
    <div
      ref={ref}
      className={cn(
        "rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] p-4",
        className
      )}
      aria-hidden="true"
      {...props}
    >
      <div className="flex items-start justify-between">
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <Skeleton className="h-5 w-24" />
            <Skeleton className="h-5 w-16 rounded-full" />
          </div>
          <Skeleton className="h-4 w-32" />
        </div>
        <Skeleton className="h-8 w-8" />
      </div>
      <div className="mt-4 flex items-center gap-4">
        <Skeleton className="h-4 w-20" />
        <Skeleton className="h-4 w-24" />
        <Skeleton className="h-4 w-16" />
      </div>
    </div>
  )
);
SkeletonDeploymentCard.displayName = "SkeletonDeploymentCard";

/**
 * Skeleton for application cards.
 * Matches the structure of ApplicationCard component.
 */
const SkeletonApplicationCard = React.forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement>>(
  ({ className, ...props }, ref) => (
    <div
      ref={ref}
      className={cn(
        "rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] p-4",
        className
      )}
      aria-hidden="true"
      {...props}
    >
      <div className="flex items-start gap-3">
        <Skeleton className="h-10 w-10 rounded-lg shrink-0" />
        <div className="flex-1 space-y-2">
          <Skeleton className="h-5 w-1/2" />
          <Skeleton className="h-4 w-3/4" />
        </div>
      </div>
      <div className="mt-4 flex items-center gap-2">
        <Skeleton className="h-6 w-16 rounded-full" />
        <Skeleton className="h-6 w-16 rounded-full" />
        <Skeleton className="h-6 w-16 rounded-full" />
      </div>
      <div className="mt-4 flex items-center justify-between">
        <Skeleton className="h-4 w-24" />
        <Skeleton className="h-8 w-20" />
      </div>
    </div>
  )
);
SkeletonApplicationCard.displayName = "SkeletonApplicationCard";

export {
  Skeleton,
  SkeletonCard,
  SkeletonStatCard,
  SkeletonTable,
  SkeletonChart,
  SkeletonListItem,
  SkeletonText,
  SkeletonInput,
  SkeletonDeploymentCard,
  SkeletonApplicationCard,
};
