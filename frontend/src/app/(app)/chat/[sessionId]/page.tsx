import { Suspense } from 'react';
import { notFound } from 'next/navigation';
import { getChatSession, getChatMessages, getChatSessions } from '@/lib/data';
import { getApplications } from '@/lib/data';
import { ChatSessionClient } from './ChatSessionClient';

interface ChatSessionPageProps {
  params: Promise<{ sessionId: string }>;
  searchParams: Promise<{ message?: string }>;
}

/**
 * Chat session page - Server Component
 * Loads specific session and displays messages with real-time updates
 * Requirements: 5.1, 5.2
 */
export default async function ChatSessionPage({ params, searchParams }: ChatSessionPageProps) {
  const { sessionId } = await params;
  const { message: initialMessage } = await searchParams;

  const sessionResult = await getChatSession(sessionId).catch(() => null);
  
  if (!sessionResult) {
    notFound();
  }

  const [messages, sessions, applications] = await Promise.all([
    getChatMessages(sessionId).catch(() => []),
    getChatSessions().catch(() => []),
    getApplications().catch(() => []),
  ]);

  return (
    <Suspense fallback={<ChatSessionSkeleton />}>
      <ChatSessionClient
        session={sessionResult}
        initialMessages={messages}
        allSessions={sessions}
        applications={applications}
        initialMessage={initialMessage}
      />
    </Suspense>
  );
}

function ChatSessionSkeleton() {
  return (
    <div className="flex h-[calc(100vh-64px)]">
      {/* Sidebar skeleton */}
      <div className="w-64 border-r border-[var(--border-default)] bg-[var(--background-secondary)] hidden md:block">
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
      <div className="flex-1 flex flex-col">
        <div className="flex-1 p-4 space-y-4">
          {[1, 2, 3].map((i) => (
            <div key={i} className={`flex ${i % 2 === 0 ? 'justify-end' : 'justify-start'}`}>
              <div className="h-20 w-2/3 bg-[var(--background-tertiary)] rounded-2xl animate-pulse" />
            </div>
          ))}
        </div>
        <div className="p-4 border-t border-[var(--border-default)]">
          <div className="h-12 bg-[var(--background-tertiary)] rounded-lg animate-pulse" />
        </div>
      </div>
    </div>
  );
}
