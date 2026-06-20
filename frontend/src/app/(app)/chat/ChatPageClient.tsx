'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { Bot, Rocket, BarChart3, Zap, RotateCcw } from 'lucide-react';
import { ChatSidebar, ChatInput } from '@/components/chat';
import { ChatProvider } from '@/contexts/ChatContext';
import { createChatSession } from '@/lib/actions/chat';
import type { ChatSession, Application } from '@/types';

interface ChatPageClientProps {
  initialSessions: ChatSession[];
  applications: Application[];
}

/**
 * Chat page client component
 * Handles new chat creation and displays empty state
 * Requirements: 5.1, 5.2
 */
export function ChatPageClient({ initialSessions, applications }: ChatPageClientProps) {
  const router = useRouter();
  const [sessions, setSessions] = useState(initialSessions);
  const [isCreating, setIsCreating] = useState(false);
  const [selectedAppId, setSelectedAppId] = useState<string | undefined>();
  const [selectedEnvId, setSelectedEnvId] = useState<string | undefined>();

  const handleNewSession = async () => {
    setIsCreating(true);
    try {
      const result = await createChatSession(selectedAppId, selectedEnvId);
      if (result.success && result.data) {
        setSessions([result.data, ...sessions]);
        router.push(`/chat/${result.data.sessionId}`);
      }
    } catch (error) {
      console.error('Failed to create chat session:', error);
    } finally {
      setIsCreating(false);
    }
  };

  const handleSendFirstMessage = async (message: string) => {
    setIsCreating(true);
    try {
      // Create session with the first message as topic
      const result = await createChatSession(selectedAppId, selectedEnvId, message.slice(0, 100));
      if (result.success && result.data) {
        setSessions([result.data, ...sessions]);
        // Navigate to the session - the message will be sent there
        router.push(`/chat/${result.data.sessionId}?message=${encodeURIComponent(message)}`);
      }
    } catch (error) {
      console.error('Failed to create chat session:', error);
    } finally {
      setIsCreating(false);
    }
  };

  const handleContextChange = (appId?: string, envId?: string) => {
    setSelectedAppId(appId);
    setSelectedEnvId(envId);
  };

  return (
    <ChatProvider initialSessions={sessions}>
      <div className="flex h-[calc(100vh-64px)]">
        {/* Sidebar */}
        <div className="w-64 flex-shrink-0 hidden md:block">
          <ChatSidebar
            sessions={sessions}
            onNewSession={handleNewSession}
          />
        </div>

        {/* Main chat area - Empty state */}
        <div className="flex-1 flex flex-col bg-[var(--background-primary)]">
          <div className="flex-1 flex items-center justify-center p-8">
            <div className="text-center max-w-md">
              <div className="w-16 h-16 rounded-full bg-gradient-to-br from-[var(--accent-purple)] to-[var(--accent-blue)] flex items-center justify-center mx-auto mb-6">
                <Bot className="h-8 w-8 text-white" />
              </div>
              <h2 className="text-2xl font-semibold text-[var(--text-primary)] mb-2">
                InfroAI Assistant
              </h2>
              <p className="text-[var(--text-secondary)] mb-8">
                I can help you deploy applications, manage infrastructure, analyze costs, and more. 
                Start a conversation to get started.
              </p>
              
              <div className="grid grid-cols-2 gap-3 mb-8">
                {[
                  { icon: <Rocket className="h-4 w-4" />, text: 'Deploy my app to production' },
                  { icon: <BarChart3 className="h-4 w-4" />, text: 'Show me current costs' },
                  { icon: <Zap className="h-4 w-4" />, text: 'Scale up my resources' },
                  { icon: <RotateCcw className="h-4 w-4" />, text: 'Rollback last deployment' },
                ].map((suggestion, index) => (
                  <button
                    key={index}
                    onClick={() => handleSendFirstMessage(suggestion.text)}
                    disabled={isCreating}
                    className="flex items-center gap-2 p-3 rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] hover:bg-[var(--background-hover)] hover:border-[var(--border-hover)] transition-colors text-left disabled:opacity-50"
                  >
                    <span className="text-[var(--text-secondary)]">{suggestion.icon}</span>
                    <span className="text-sm text-[var(--text-secondary)]">{suggestion.text}</span>
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Input area */}
          <ChatInput
            onSend={handleSendFirstMessage}
            disabled={isCreating}
            placeholder="Ask me anything about your deployments..."
            contextSelector={{
              apps: applications,
              selectedAppId,
              selectedEnvId,
              onSelect: handleContextChange,
            }}
          />
        </div>
      </div>
    </ChatProvider>
  );
}

export default ChatPageClient;
