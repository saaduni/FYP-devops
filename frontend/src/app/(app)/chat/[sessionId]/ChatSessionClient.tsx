'use client';

import React, { useEffect, useRef, useState, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import { ChatSidebar, ChatMessage, ChatInput, StreamingText, AIThinkingIndicator } from '@/components/chat';
import { ChatProvider, useChat } from '@/contexts/ChatContext';
import { useAuth } from '@/contexts/AuthContext';
import { createChatSession, sendMessage as sendMessageAction } from '@/lib/actions/chat';
import { Bot } from 'lucide-react';
import type { ChatSession, ChatMessage as ChatMessageType, Application } from '@/types';

interface ChatSessionClientProps {
  session: ChatSession;
  initialMessages: ChatMessageType[];
  allSessions: ChatSession[];
  applications: Application[];
  initialMessage?: string;
}

/**
 * Chat session client component
 * Displays messages with real-time updates via WebSocket
 * Requirements: 5.1, 5.2, 5.6
 */
export function ChatSessionClient({
  session,
  initialMessages,
  allSessions,
  applications,
  initialMessage,
}: ChatSessionClientProps) {
  return (
    <ChatProvider
      initialSessions={allSessions}
      initialMessages={initialMessages}
      initialSession={session}
    >
      <ChatSessionContent
        session={session}
        applications={applications}
        initialMessage={initialMessage}
      />
    </ChatProvider>
  );
}

/**
 * Format agent identifier into a human-readable name
 * e.g., "security_agent" -> "Security Agent", "cost_optimizer" -> "Cost Optimizer"
 */
function formatAgentName(agent: string): string {
  return agent
    .split('_')
    .map(word => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ');
}

interface ChatSessionContentProps {
  session: ChatSession;
  applications: Application[];
  initialMessage?: string;
}

function ChatSessionContent({ session, applications, initialMessage }: ChatSessionContentProps) {
  const router = useRouter();
  const { user } = useAuth();
  const {
    sessions,
    messages,
    isStreaming,
    streamingContent,
    isConnected,
    isWaitingForResponse,
    activeAgent,
    activeStage,
    agentStatusMessage,
    addMessage,
    connectToSession,
    disconnect,
    sendMessage,
    setContext,
    selectedAppId,
    selectedEnvId,
  } = useChat();

  const [isSending, setIsSending] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const initialMessageSentRef = useRef(false);

  // Auto-scroll to bottom when new messages arrive
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, streamingContent, isWaitingForResponse]);

  // Connect to WebSocket when component mounts
  // Uses isMounted ref to handle React Strict Mode double-mount gracefully
  const isMountedRef = useRef(false);

  useEffect(() => {
    // Skip the first Strict Mode unmount cycle
    isMountedRef.current = true;

    console.log('Attempting to connect to WebSocket for session:', session.sessionId);

    // Get token from cookie for WebSocket connection
    const token = document.cookie
      .split('; ')
      .find(row => row.startsWith('auth_token='))
      ?.split('=')[1];

    console.log('Token found:', !!token);

    // Small delay to let Strict Mode's unmount-remount settle
    const connectTimeout = setTimeout(() => {
      if (isMountedRef.current && session.sessionId) {
        connectToSession(session.sessionId, token || '');
      }
    }, 100);

    return () => {
      isMountedRef.current = false;
      clearTimeout(connectTimeout);
      disconnect();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session.sessionId]);

  // Send initial message if provided (from new chat creation)
  // Wait for connection before sending
  useEffect(() => {
    if (initialMessage && !initialMessageSentRef.current && isConnected) {
      initialMessageSentRef.current = true;
      // Small delay to ensure connection is stable
      const timer = setTimeout(() => {
        handleSendMessage(initialMessage);
      }, 200);
      return () => clearTimeout(timer);
    }
  }, [initialMessage, isConnected]);

  const handleSendMessage = async (content: string) => {
    if (!content.trim() || isSending || !isConnected) return;

    setIsSending(true);

    // Add user message to the context messages (single source of truth)
    const userMessage: ChatMessageType = {
      messageId: `temp-${Date.now()}`,
      sessionId: session.sessionId,
      senderType: 'user',
      senderId: user?.uid || 'unknown',
      content,
      role: 'user',
      createdAt: new Date().toISOString(),
    };

    // Add message to context so it persists through state updates
    addMessage(userMessage);

    try {
      // Send via WebSocket directly (this also sets isWaitingForResponse)
      sendMessage(content);
    } catch (error) {
      console.error('Error sending message:', error);
    } finally {
      setIsSending(false);
    }
  };

  const handleNewSession = async () => {
    try {
      const result = await createChatSession(selectedAppId, selectedEnvId);
      if (result.success && result.data) {
        router.push(`/chat/${result.data.sessionId}`);
      }
    } catch (error) {
      console.error('Failed to create chat session:', error);
    }
  };

  const handleContextChange = (appId?: string, envId?: string) => {
    setContext(appId, envId);
  };

  return (
    <div className="flex h-[calc(100vh-64px)]">
      {/* Sidebar */}
      <div className="w-64 flex-shrink-0 hidden md:block">
        <ChatSidebar
          sessions={sessions}
          onNewSession={handleNewSession}
        />
      </div>

      {/* Main chat area */}
      <div className="flex-1 flex flex-col bg-[var(--background-primary)]">
        {/* Session header */}
        <div className="px-4 py-3 border-b border-[var(--border-default)] bg-[var(--background-secondary)]">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-medium text-[var(--text-primary)]">
                {session.topic || 'New conversation'}
              </h2>
              {session.appId && (
                <p className="text-xs text-[var(--text-tertiary)]">
                  {session.envId ? `${session.appId} / ${session.envId}` : session.appId}
                </p>
              )}
            </div>
            <div className="flex items-center gap-2">
              <span className={`w-2 h-2 rounded-full ${isConnected ? 'bg-[var(--status-success)]' : 'bg-[var(--status-neutral)]'}`} />
              <span className="text-xs text-[var(--text-tertiary)]">
                {isConnected ? 'Connected' : 'Connecting...'}
              </span>
            </div>
          </div>
        </div>

        {/* Messages area */}
        <div className="flex-1 overflow-y-auto p-4">
          {messages.length === 0 ? (
            <div className="flex items-center justify-center h-full">
              <div className="text-center">
                <div className="w-12 h-12 rounded-full bg-gradient-to-br from-[var(--accent-purple)] to-[var(--accent-blue)] flex items-center justify-center mx-auto mb-4">
                  <Bot className="h-6 w-6 text-white" />
                </div>
                <p className="text-[var(--text-secondary)]">
                  Start the conversation by sending a message
                </p>
              </div>
            </div>
          ) : (
            <>
              {messages.map((message) => (
                <ChatMessage key={message.messageId} message={message} />
              ))}

              {/* AI Thinking Indicator - shows which agent is active */}
              {isWaitingForResponse && !isStreaming && (
                <AIThinkingIndicator
                  stage={activeStage || 'thinking'}
                  context={agentStatusMessage || 'Processing your request...'}
                  className="mb-4"
                />
              )}

              {/* Streaming AI response */}
              {isStreaming && streamingContent && (
                <div className="flex justify-start mb-4">
                  <div className="flex items-end gap-2 max-w-[80%]">
                    <div className="flex-shrink-0 w-8 h-8 rounded-full bg-gradient-to-br from-[var(--accent-purple)] to-[var(--accent-blue)] flex items-center justify-center">
                      <Bot className="h-4 w-4 text-white" />
                    </div>
                    <div className="px-4 py-3 rounded-2xl rounded-bl-md bg-[var(--background-secondary)] border border-[var(--border-default)]">
                      <StreamingText text={streamingContent} />
                    </div>
                  </div>
                </div>
              )}
            </>
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Input area */}
        <ChatInput
          onSend={handleSendMessage}
          disabled={isSending || !isConnected || isWaitingForResponse}
          placeholder={
            !isConnected
              ? 'Connecting...'
              : isWaitingForResponse
                ? activeAgent
                  ? `${formatAgentName(activeAgent)} is processing...`
                  : 'AI is working...'
                : 'Type a message...'
          }
          contextSelector={{
            apps: applications,
            selectedAppId,
            selectedEnvId,
            onSelect: handleContextChange,
          }}
        />
      </div>
    </div>
  );
}

export default ChatSessionClient;
