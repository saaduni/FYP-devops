'use client';

import React, { useState, useRef, useEffect, useCallback } from 'react';
import { Send, Paperclip, ChevronDown } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import type { Application, Environment } from '@/types';

interface ContextSelectorProps {
  apps: Application[];
  selectedAppId?: string;
  selectedEnvId?: string;
  onSelect: (appId?: string, envId?: string) => void;
}

interface ChatInputProps {
  onSend: (message: string) => void;
  disabled?: boolean;
  placeholder?: string;
  contextSelector?: ContextSelectorProps;
}

/**
 * Chat message input with context selector.
 * Auto-resizing textarea, send button, attachment button.
 * Requirements: 5.7
 */
export function ChatInput({
  onSend,
  disabled = false,
  placeholder = 'Type a message...',
  contextSelector,
}: ChatInputProps) {
  const [message, setMessage] = useState('');
  const [showContextMenu, setShowContextMenu] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const contextMenuRef = useRef<HTMLDivElement>(null);

  // Auto-resize textarea
  const adjustTextareaHeight = useCallback(() => {
    const textarea = textareaRef.current;
    if (textarea) {
      textarea.style.height = 'auto';
      textarea.style.height = `${Math.min(textarea.scrollHeight, 200)}px`;
    }
  }, []);

  useEffect(() => {
    adjustTextareaHeight();
  }, [message, adjustTextareaHeight]);

  // Close context menu on outside click
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (contextMenuRef.current && !contextMenuRef.current.contains(event.target as Node)) {
        setShowContextMenu(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (message.trim() && !disabled) {
      onSend(message.trim());
      setMessage('');
      if (textareaRef.current) {
        textareaRef.current.style.height = 'auto';
      }
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit(e);
    }
  };

  const selectedApp = contextSelector?.apps.find(app => app.appId === contextSelector.selectedAppId);
  const selectedEnv = selectedApp?.environments.find(env => env.envId === contextSelector?.selectedEnvId);

  return (
    <form onSubmit={handleSubmit} className="border-t border-[var(--border-default)] bg-[var(--background-secondary)] p-4">
      {/* Context selector */}
      {contextSelector && (
        <div className="mb-3 relative" ref={contextMenuRef}>
          <button
            type="button"
            onClick={() => setShowContextMenu(!showContextMenu)}
            className={cn(
              'flex items-center gap-2 px-3 py-1.5 rounded-md text-sm transition-colors',
              'bg-[var(--background-tertiary)] hover:bg-[var(--background-hover)]',
              'text-[var(--text-secondary)]'
            )}
          >
            <span>
              {selectedApp ? (
                <>
                  {selectedApp.name}
                  {selectedEnv && <span className="text-[var(--text-tertiary)]"> / {selectedEnv.name}</span>}
                </>
              ) : (
                'Select context (optional)'
              )}
            </span>
            <ChevronDown className="h-4 w-4" />
          </button>

          {showContextMenu && (
            <div className="absolute bottom-full left-0 mb-2 w-64 bg-[var(--background-secondary)] border border-[var(--border-default)] rounded-lg shadow-lg z-10">
              <div className="p-2">
                <button
                  type="button"
                  onClick={() => {
                    contextSelector.onSelect(undefined, undefined);
                    setShowContextMenu(false);
                  }}
                  className="w-full text-left px-3 py-2 rounded-md text-sm text-[var(--text-secondary)] hover:bg-[var(--background-hover)]"
                >
                  No context
                </button>
                {contextSelector.apps.map((app) => (
                  <div key={app.appId}>
                    <button
                      type="button"
                      onClick={() => {
                        contextSelector.onSelect(app.appId, undefined);
                        setShowContextMenu(false);
                      }}
                      className={cn(
                        'w-full text-left px-3 py-2 rounded-md text-sm hover:bg-[var(--background-hover)]',
                        contextSelector.selectedAppId === app.appId && !contextSelector.selectedEnvId
                          ? 'bg-[var(--background-active)] text-[var(--text-primary)]'
                          : 'text-[var(--text-secondary)]'
                      )}
                    >
                      {app.name}
                    </button>
                    {app.environments.map((env) => (
                      <button
                        key={env.envId}
                        type="button"
                        onClick={() => {
                          contextSelector.onSelect(app.appId, env.envId);
                          setShowContextMenu(false);
                        }}
                        className={cn(
                          'w-full text-left px-3 py-2 pl-6 rounded-md text-sm hover:bg-[var(--background-hover)]',
                          contextSelector.selectedAppId === app.appId && contextSelector.selectedEnvId === env.envId
                            ? 'bg-[var(--background-active)] text-[var(--text-primary)]'
                            : 'text-[var(--text-tertiary)]'
                        )}
                      >
                        └ {env.name}
                      </button>
                    ))}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Input area */}
      <div className="flex items-end gap-2">
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="flex-shrink-0"
          disabled={disabled}
          aria-label="Attach file"
        >
          <Paperclip className="h-5 w-5" />
        </Button>

        <div className="flex-1 relative">
          <textarea
            ref={textareaRef}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={placeholder}
            disabled={disabled}
            rows={1}
            className={cn(
              'w-full resize-none rounded-lg border bg-[var(--background-primary)] px-4 py-3',
              'text-sm text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)]',
              'focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)] focus:border-transparent',
              'disabled:opacity-50 disabled:cursor-not-allowed',
              'border-[var(--border-default)]'
            )}
            style={{ minHeight: '48px', maxHeight: '200px' }}
          />
        </div>

        <Button
          type="submit"
          variant="primary"
          size="icon"
          className="flex-shrink-0"
          disabled={disabled || !message.trim()}
          aria-label="Send message"
        >
          <Send className="h-5 w-5" />
        </Button>
      </div>

      <p className="text-xs text-[var(--text-tertiary)] mt-2 text-center">
        Press Enter to send, Shift+Enter for new line
      </p>
    </form>
  );
}

export default ChatInput;
