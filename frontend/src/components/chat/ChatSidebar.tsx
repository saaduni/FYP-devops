'use client';

import React from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { Plus, MessageSquare } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import type { ChatSession } from '@/types';

interface ChatSidebarProps {
  sessions: ChatSession[];
  onNewSession?: () => void;
}

/**
 * Chat sessions list sidebar.
 * Shows session topic, last message preview, timestamp.
 * "New Chat" button at top.
 * Requirements: 5.1
 */
export function ChatSidebar({ sessions, onNewSession }: ChatSidebarProps) {
  const pathname = usePathname();

  const formatTimestamp = (dateString: string) => {
    const date = new Date(dateString);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffDays = Math.floor(diffMs / (1000 * 60 * 60 * 24));

    if (diffDays === 0) {
      return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    } else if (diffDays === 1) {
      return 'Yesterday';
    } else if (diffDays < 7) {
      return date.toLocaleDateString([], { weekday: 'short' });
    } else {
      return date.toLocaleDateString([], { month: 'short', day: 'numeric' });
    }
  };

  const getSessionPreview = (session: ChatSession) => {
    if (session.topic) {
      return session.topic;
    }
    if (session.appId) {
      return `Chat about ${session.appId}`;
    }
    return 'New conversation';
  };

  return (
    <div className="flex flex-col h-full bg-[var(--background-secondary)] border-r border-[var(--border-default)]">
      {/* Header with New Chat button */}
      <div className="p-4 border-b border-[var(--border-default)]">
        <Button
          variant="secondary"
          className="w-full justify-start gap-2"
          onClick={onNewSession}
        >
          <Plus className="h-4 w-4" />
          New Chat
        </Button>
      </div>

      {/* Sessions list */}
      <div className="flex-1 overflow-y-auto">
        {sessions.length === 0 ? (
          <div className="p-4 text-center text-[var(--text-tertiary)]">
            <MessageSquare className="h-8 w-8 mx-auto mb-2 opacity-50" />
            <p className="text-sm">No conversations yet</p>
            <p className="text-xs mt-1">Start a new chat to begin</p>
          </div>
        ) : (
          <div className="py-2">
            {sessions.map((session) => {
              const isActive = pathname === `/chat/${session.sessionId}`;
              
              return (
                <Link
                  key={session.sessionId}
                  href={`/chat/${session.sessionId}`}
                  className={cn(
                    'block px-4 py-3 mx-2 rounded-md transition-colors',
                    'hover:bg-[var(--background-hover)]',
                    isActive && 'bg-[var(--background-active)] border-l-2 border-[var(--accent-blue)]'
                  )}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex-1 min-w-0">
                      <p className={cn(
                        'text-sm font-medium truncate',
                        isActive ? 'text-[var(--text-primary)]' : 'text-[var(--text-secondary)]'
                      )}>
                        {getSessionPreview(session)}
                      </p>
                      {session.appId && (
                        <p className="text-xs text-[var(--text-tertiary)] truncate mt-0.5">
                          {session.envId ? `${session.appId} / ${session.envId}` : session.appId}
                        </p>
                      )}
                    </div>
                    <span className="text-xs text-[var(--text-tertiary)] whitespace-nowrap">
                      {formatTimestamp(session.lastMessageAt)}
                    </span>
                  </div>
                </Link>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}

export default ChatSidebar;
