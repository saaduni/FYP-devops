'use client';

import React, {
  createContext,
  useContext,
  useState,
  useCallback,
  useEffect,
  useRef,
} from 'react';
import { wsManager } from '@/lib/websocket';
import type { ChatSession, ChatMessage, Application, AIActivityStage } from '@/types';

/**
 * Chat state interface
 */
interface ChatState {
  sessions: ChatSession[];
  currentSession: ChatSession | null;
  messages: ChatMessage[];
  isStreaming: boolean;
  streamingContent: string;
  isConnected: boolean;
  isLoading: boolean;
  isWaitingForResponse: boolean;
  error: string | null;
  activeAgent: string | null;
  activeStage: AIActivityStage;
  agentStatusMessage: string;
}

/**
 * Chat context value interface
 */
interface ChatContextValue extends ChatState {
  // Session management
  setSessions: (sessions: ChatSession[]) => void;
  setCurrentSession: (session: ChatSession | null) => void;
  addSession: (session: ChatSession) => void;

  // Message management
  setMessages: (messages: ChatMessage[]) => void;
  addMessage: (message: ChatMessage) => void;

  // WebSocket management
  connectToSession: (sessionId: string, token: string) => void;
  disconnect: () => void;
  sendMessage: (content: string) => void;

  // Streaming
  appendStreamChunk: (chunk: string) => void;
  completeStreaming: () => void;

  // Context (app/env)
  selectedAppId: string | undefined;
  selectedEnvId: string | undefined;
  setContext: (appId?: string, envId?: string) => void;

  // Error handling
  clearError: () => void;

  // Waiting state
  setWaitingForResponse: (waiting: boolean) => void;
}

const ChatContext = createContext<ChatContextValue | undefined>(undefined);

interface ChatProviderProps {
  children: React.ReactNode;
  initialSessions?: ChatSession[];
  initialMessages?: ChatMessage[];
  initialSession?: ChatSession | null;
}

/**
 * ChatProvider component
 * Manages chat sessions, messages, and WebSocket connections
 * Tracks which LangGraph agent is currently processing the request
 * Requirements: 5.2, 5.6, 5.8
 */
export function ChatProvider({
  children,
  initialSessions = [],
  initialMessages = [],
  initialSession = null,
}: ChatProviderProps) {
  const [state, setState] = useState<ChatState>({
    sessions: initialSessions,
    currentSession: initialSession,
    messages: initialMessages,
    isStreaming: false,
    streamingContent: '',
    isConnected: false,
    isLoading: false,
    isWaitingForResponse: false,
    error: null,
    activeAgent: null,
    activeStage: 'idle',
    agentStatusMessage: '',
  });

  const [selectedAppId, setSelectedAppId] = useState<string | undefined>(
    initialSession?.appId
  );
  const [selectedEnvId, setSelectedEnvId] = useState<string | undefined>(
    initialSession?.envId
  );

  const wsKeyRef = useRef<string | null>(null);

  // Cleanup WebSocket on unmount
  useEffect(() => {
    return () => {
      if (wsKeyRef.current) {
        wsManager.disconnect(wsKeyRef.current);
      }
    };
  }, []);

  // Session management
  const setSessions = useCallback((sessions: ChatSession[]) => {
    setState((prev) => ({ ...prev, sessions }));
  }, []);

  const setCurrentSession = useCallback((session: ChatSession | null) => {
    setState((prev) => ({ ...prev, currentSession: session }));
    if (session) {
      setSelectedAppId(session.appId);
      setSelectedEnvId(session.envId);
    }
  }, []);

  const addSession = useCallback((session: ChatSession) => {
    setState((prev) => ({
      ...prev,
      sessions: [session, ...prev.sessions],
    }));
  }, []);

  // Message management
  const setMessages = useCallback((messages: ChatMessage[]) => {
    setState((prev) => ({ ...prev, messages }));
  }, []);

  const addMessage = useCallback((message: ChatMessage) => {
    setState((prev) => ({
      ...prev,
      messages: [...prev.messages, message],
    }));
  }, []);

  // WebSocket management
  const connectToSession = useCallback((sessionId: string, token: string) => {
    // Disconnect existing connection
    if (wsKeyRef.current) {
      wsManager.disconnect(wsKeyRef.current);
    }

    setState((prev) => ({ ...prev, isLoading: true, error: null }));

    const key = wsManager.connectChat(sessionId, token, {
      onMessage: (message) => {
        setState((prev) => {
          // Prevent duplicate messages by checking messageId
          const isDuplicate = prev.messages.some(m => m.messageId === message.messageId);
          if (isDuplicate) {
            return {
              ...prev,
              isStreaming: false,
              streamingContent: '',
              isWaitingForResponse: false,
              activeAgent: null,
              activeStage: 'idle' as AIActivityStage,
              agentStatusMessage: '',
            };
          }
          return {
            ...prev,
            messages: [...prev.messages, message],
            isStreaming: false,
            streamingContent: '',
            isWaitingForResponse: false,
            activeAgent: null,
            activeStage: 'idle' as AIActivityStage,
            agentStatusMessage: '',
          };
        });
      },
      onStreamChunk: (chunk) => {
        setState((prev) => ({
          ...prev,
          isStreaming: true,
          streamingContent: prev.streamingContent + chunk,
        }));
      },
      onAgentStatus: (data) => {
        // Update the active agent and stage from LangGraph pipeline
        setState((prev) => ({
          ...prev,
          isWaitingForResponse: true,
          activeAgent: data.agent,
          activeStage: data.stage as AIActivityStage,
          agentStatusMessage: data.message,
        }));
      },
      onConnect: () => {
        setState((prev) => ({
          ...prev,
          isConnected: true,
          isLoading: false,
        }));
      },
      onDisconnect: () => {
        setState((prev) => ({
          ...prev,
          isConnected: false,
        }));
      },
      onError: (error) => {
        setState((prev) => ({
          ...prev,
          error: 'Connection error. Attempting to reconnect...',
          isLoading: false,
          isWaitingForResponse: false,
          activeAgent: null,
          activeStage: 'idle' as AIActivityStage,
          agentStatusMessage: '',
        }));
      },
    });

    wsKeyRef.current = key;
  }, []);

  const disconnect = useCallback(() => {
    if (wsKeyRef.current) {
      wsManager.disconnect(wsKeyRef.current);
      wsKeyRef.current = null;
    }
    setState((prev) => ({
      ...prev,
      isConnected: false,
    }));
  }, []);

  const sendMessage = useCallback((content: string) => {
    if (wsKeyRef.current && wsManager.isConnected(wsKeyRef.current)) {
      // Set waiting state before sending
      setState((prev) => ({
        ...prev,
        isWaitingForResponse: true,
        activeAgent: null,
        activeStage: 'thinking' as AIActivityStage,
        agentStatusMessage: 'Processing your request...',
      }));
      // Send message directly through WebSocket with session_id and app context
      wsManager.send(wsKeyRef.current, {
        type: 'message',
        content,
        session_id: state.currentSession?.sessionId,
        app_id: selectedAppId,
      });
    } else {
      setState((prev) => ({
        ...prev,
        error: 'Not connected to chat server',
      }));
    }
  }, [state.currentSession?.sessionId, selectedAppId]);

  // Waiting state management
  const setWaitingForResponse = useCallback((waiting: boolean) => {
    setState((prev) => ({ ...prev, isWaitingForResponse: waiting }));
  }, []);

  // Streaming management
  const appendStreamChunk = useCallback((chunk: string) => {
    setState((prev) => ({
      ...prev,
      isStreaming: true,
      streamingContent: prev.streamingContent + chunk,
    }));
  }, []);

  const completeStreaming = useCallback(() => {
    setState((prev) => ({
      ...prev,
      isStreaming: false,
      streamingContent: '',
    }));
  }, []);

  // Context management
  const setContext = useCallback((appId?: string, envId?: string) => {
    setSelectedAppId(appId);
    setSelectedEnvId(envId);
  }, []);

  // Error handling
  const clearError = useCallback(() => {
    setState((prev) => ({ ...prev, error: null }));
  }, []);

  const value: ChatContextValue = {
    ...state,
    setSessions,
    setCurrentSession,
    addSession,
    setMessages,
    addMessage,
    connectToSession,
    disconnect,
    sendMessage,
    appendStreamChunk,
    completeStreaming,
    selectedAppId,
    selectedEnvId,
    setContext,
    clearError,
    setWaitingForResponse,
  };

  return (
    <ChatContext.Provider value={value}>
      {children}
    </ChatContext.Provider>
  );
}

/**
 * Hook to access chat context
 * Must be used within ChatProvider
 */
export function useChat(): ChatContextValue {
  const context = useContext(ChatContext);
  if (context === undefined) {
    throw new Error('useChat must be used within a ChatProvider');
  }
  return context;
}

export { ChatContext };
