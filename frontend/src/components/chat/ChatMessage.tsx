'use client';

import React from 'react';
import { Bot, User } from 'lucide-react';
import { cn } from '@/lib/utils';
import type { ChatMessage as ChatMessageType } from '@/types';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

interface ChatMessageProps {
  message: ChatMessageType;
  isStreaming?: boolean;
}

/**
 * Single chat message bubble.
 * - User: Right-aligned, subtle background
 * - AI: Left-aligned with avatar, supports markdown
 * - System: Centered, muted text
 * Requirements: 5.3, 5.4
 */
export function ChatMessage({ message, isStreaming = false }: ChatMessageProps) {
  const { senderType, content, createdAt } = message;

  const formatTime = (dateString: string) => {
    return new Date(dateString).toLocaleTimeString([], {
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  // System message - centered
  if (senderType === 'system') {
    return (
      <div className="flex justify-center my-4">
        <div className="px-4 py-2 rounded-full bg-[var(--background-tertiary)] text-[var(--text-tertiary)] text-sm">
          {content}
        </div>
      </div>
    );
  }

  // User message - right-aligned
  if (senderType === 'user') {
    return (
      <div className="flex justify-end mb-4">
        <div className="flex items-end gap-2 max-w-[80%]">
          <div className="flex flex-col items-end">
            <div className="px-4 py-3 rounded-2xl rounded-br-md bg-[var(--accent-blue)] text-white">
              <p className="text-sm whitespace-pre-wrap">{content}</p>
            </div>
            <span className="text-xs text-[var(--text-tertiary)] mt-1">
              {formatTime(createdAt)}
            </span>
          </div>
          <div className="flex-shrink-0 w-8 h-8 rounded-full bg-[var(--background-tertiary)] flex items-center justify-center">
            <User className="h-4 w-4 text-[var(--text-secondary)]" />
          </div>
        </div>
      </div>
    );
  }

  // AI message - left-aligned with avatar
  return (
    <div className="flex justify-start mb-4">
      <div className="flex items-end gap-2 max-w-[80%]">
        <div className="flex-shrink-0 w-8 h-8 rounded-full bg-gradient-to-br from-[var(--accent-purple)] to-[var(--accent-blue)] flex items-center justify-center">
          <Bot className="h-4 w-4 text-white" />
        </div>
        <div className="flex flex-col">
          <div className="px-4 py-3 rounded-2xl rounded-bl-md bg-[var(--background-secondary)] border border-[var(--border-default)]">
            <MessageContent content={content} isStreaming={isStreaming} />
          </div>
          <span className="text-xs text-[var(--text-tertiary)] mt-1">
            {formatTime(createdAt)}
          </span>
        </div>
      </div>
    </div>
  );
}

/**
 * Message content with markdown and code block support
 */
function MessageContent({ content, isStreaming }: { content: string; isStreaming: boolean }) {
  return (
    <div className={cn('text-sm text-[var(--text-primary)]', isStreaming && 'animate-pulse')}>
      <div className="markdown-content">
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          components={{
            p: ({node, ...props}) => <p className="my-2 leading-relaxed" {...props} />,
            strong: ({node, ...props}) => <strong className="font-semibold text-[var(--text-primary)]" {...props} />,
            em: ({node, ...props}) => <em className="italic" {...props} />,
            code: ({node, inline, ...props}: any) =>
              inline ? (
                <code className="px-1.5 py-0.5 rounded bg-[var(--background-tertiary)] text-[var(--accent-purple)] text-xs font-mono" {...props} />
              ) : (
                <code className="block p-3 rounded-lg bg-[var(--background-tertiary)] text-xs font-mono overflow-x-auto my-2" {...props} />
              ),
            pre: ({node, ...props}) => <pre className="my-2" {...props} />,
            ul: ({node, ...props}) => <ul className="my-2 ml-4 list-disc space-y-1" {...props} />,
            ol: ({node, ...props}) => <ol className="my-2 ml-4 list-decimal space-y-1" {...props} />,
            li: ({node, ...props}) => <li className="leading-relaxed" {...props} />,
            h1: ({node, ...props}) => <h1 className="text-lg font-semibold mt-4 mb-2" {...props} />,
            h2: ({node, ...props}) => <h2 className="text-base font-semibold mt-3 mb-2" {...props} />,
            h3: ({node, ...props}) => <h3 className="text-sm font-semibold mt-3 mb-1" {...props} />,
            blockquote: ({node, ...props}) => <blockquote className="border-l-4 border-[var(--accent-purple)] pl-4 my-2 italic text-[var(--text-secondary)]" {...props} />,
            table: ({node, ...props}) => <div className="overflow-x-auto my-2"><table className="min-w-full border-collapse" {...props} /></div>,
            th: ({node, ...props}) => <th className="border border-[var(--border-default)] px-3 py-2 bg-[var(--background-tertiary)] font-semibold text-left" {...props} />,
            td: ({node, ...props}) => <td className="border border-[var(--border-default)] px-3 py-2" {...props} />,
          }}
        >
          {content}
        </ReactMarkdown>
      </div>
      {isStreaming && (
        <span className="inline-block w-2 h-4 ml-1 bg-[var(--text-primary)] animate-blink" />
      )}
    </div>
  );
}

export default ChatMessage;
