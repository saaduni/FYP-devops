import { Suspense } from 'react';
import { getChatSessions } from '@/lib/data';
import { getApplications } from '@/lib/data';
import { ChatPageClient } from './ChatPageClient';

/**
 * Chat page - Server Component
 * Fetches chat sessions and renders the chat interface
 * Requirements: 5.1
 */
export default async function ChatPage() {
  const [sessions, applications] = await Promise.all([
    getChatSessions().catch(() => []),
    getApplications().catch(() => []),
  ]);

  return (
    <Suspense fallback={<ChatPageSkeleton />}>
      <ChatPageClient 
        initialSessions={sessions} 
        applications={applications}
      />
    </Suspense>
  );
}

function ChatPageSkeleton() {
  return (
    <div className="flex h-[calc(100vh-64px)]">
      {/* Sidebar skeleton */}
      <div className="w-64 border-r border-[var(--border-default)] bg-[var(--background-secondary)]">
        <div className="p-4 border-b border-[var(--border-default)]">
          <div className="h-10 bg-[var(--background-tertiary)] rounded-md animate-pulse" />
        </div>
        <div className="p-4 space-y-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-16 bg-[var(--background-tertiary)] rounded-md animate-pulse" />
          ))}
        </div>
      </div>
      {/* Main area skeleton */}
      <div className="flex-1 flex items-center justify-center">
        <div className="text-center">
          <div className="h-12 w-12 bg-[var(--background-tertiary)] rounded-full mx-auto mb-4 animate-pulse" />
          <div className="h-6 w-48 bg-[var(--background-tertiary)] rounded mx-auto animate-pulse" />
        </div>
      </div>
    </div>
  );
}
