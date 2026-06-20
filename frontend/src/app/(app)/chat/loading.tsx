import { Skeleton, SkeletonListItem } from "@/components/ui/skeleton";

/**
 * Loading state for the chat page.
 * Displays skeleton loaders matching chat layout.
 * 
 * Requirements: 14.1 - THE System SHALL display skeleton loaders during content loading
 */
export default function ChatLoading() {
  return (
    <div className="flex h-full" aria-busy="true" aria-label="Loading chat">
      {/* Sidebar skeleton */}
      <div className="hidden w-72 flex-shrink-0 border-r border-[var(--border-default)] bg-[var(--background-secondary)] md:block">
        <div className="p-4">
          <Skeleton className="h-10 w-full" />
        </div>
        <div className="space-y-1 px-2">
          {Array.from({ length: 6 }).map((_, i) => (
            <SkeletonListItem key={i} showAvatar={false} />
          ))}
        </div>
      </div>

      {/* Main chat area skeleton */}
      <div className="flex flex-1 flex-col">
        {/* Chat header */}
        <div className="flex items-center justify-between border-b border-[var(--border-default)] p-4">
          <div className="flex items-center gap-3">
            <Skeleton className="h-10 w-10 rounded-full" />
            <div className="space-y-1">
              <Skeleton className="h-5 w-32" />
              <Skeleton className="h-3 w-24" />
            </div>
          </div>
          <Skeleton className="h-8 w-8" />
        </div>

        {/* Messages area */}
        <div className="flex-1 space-y-4 overflow-y-auto p-4">
          {/* AI message */}
          <div className="flex gap-3">
            <Skeleton className="h-8 w-8 rounded-full shrink-0" />
            <div className="max-w-[70%] space-y-2">
              <Skeleton className="h-4 w-64" />
              <Skeleton className="h-4 w-48" />
              <Skeleton className="h-4 w-56" />
            </div>
          </div>

          {/* User message */}
          <div className="flex justify-end">
            <div className="max-w-[70%] space-y-2">
              <Skeleton className="h-4 w-40" />
            </div>
          </div>

          {/* AI message */}
          <div className="flex gap-3">
            <Skeleton className="h-8 w-8 rounded-full shrink-0" />
            <div className="max-w-[70%] space-y-2">
              <Skeleton className="h-4 w-72" />
              <Skeleton className="h-4 w-56" />
            </div>
          </div>
        </div>

        {/* Input area */}
        <div className="border-t border-[var(--border-default)] p-4">
          <div className="flex gap-3">
            <Skeleton className="h-12 flex-1 rounded-lg" />
            <Skeleton className="h-12 w-12 rounded-lg" />
          </div>
        </div>
      </div>
    </div>
  );
}
