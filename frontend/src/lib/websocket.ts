/**
 * WebSocket Manager for real-time updates
 * Handles chat streaming and deployment status updates
 * Implements automatic reconnection with exponential backoff
 */

import type { ChatMessage, DeploymentStatus } from '@/types';

const WS_URL = process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000';

export interface WebSocketConfig {
  maxReconnectAttempts?: number;
  baseDelay?: number;
  maxDelay?: number;
}

export interface ConnectionState {
  isConnected: boolean;
  reconnectAttempts: number;
  lastError?: string;
}

type MessageHandler<T> = (data: T) => void;
type ErrorHandler = (error: Event | Error) => void;
type ConnectionHandler = () => void;

interface WebSocketConnection {
  socket: WebSocket;
  reconnectAttempts: number;
  reconnectTimeout?: ReturnType<typeof setTimeout>;
  shouldReconnect: boolean;
}

/**
 * Calculate exponential backoff delay
 * Delays: 1s, 2s, 4s, 8s, 16s (capped at maxDelay)
 */
export function calculateBackoffDelay(
  attempt: number,
  baseDelay: number = 1000,
  maxDelay: number = 16000
): number {
  const delay = baseDelay * Math.pow(2, attempt);
  return Math.min(delay, maxDelay);
}

class WebSocketManager {
  private connections: Map<string, WebSocketConnection> = new Map();
  private config: Required<WebSocketConfig>;

  constructor(config: WebSocketConfig = {}) {
    this.config = {
      maxReconnectAttempts: config.maxReconnectAttempts ?? 5,
      baseDelay: config.baseDelay ?? 1000,
      maxDelay: config.maxDelay ?? 16000,
    };
  }

  /**
   * Connect to chat WebSocket for message streaming
   * Implements automatic reconnection with exponential backoff
   */
  connectChat(
    sessionId: string,
    token: string,
    handlers: {
      onMessage: MessageHandler<ChatMessage>;
      onStreamChunk?: MessageHandler<string>;
      onStatus?: MessageHandler<string>;
      onAgentStatus?: (data: { agent: string; stage: string; message: string }) => void;
      onError?: ErrorHandler;
      onConnect?: ConnectionHandler;
      onDisconnect?: ConnectionHandler;
    }
  ): string {
    const key = `chat-${sessionId}`;

    // Close existing connection if any
    this.disconnect(key);

    // Connect to the WebSocket endpoint with token and session info
    const params = new URLSearchParams();
    params.set('session_id', sessionId);
    if (token) {
      params.set('token', token);
    }
    const url = `${WS_URL}/api/ws/chat?${params.toString()}`;

    console.log('Connecting to WebSocket:', url);

    const connect = (): WebSocket => {
      const socket = new WebSocket(url);

      socket.onopen = () => {
        console.log('WebSocket connected successfully');
        const conn = this.connections.get(key);
        if (conn) {
          conn.reconnectAttempts = 0;
        }
        handlers.onConnect?.();
      };

      socket.onmessage = (event) => {
        console.log('WebSocket message received:', event.data);
        try {
          const data = JSON.parse(event.data);

          // Handle different message types from backend
          if (data.type === 'response') {
            // AI response - create a ChatMessage object
            const message: ChatMessage = {
              messageId: `ai-${Date.now()}`,
              sessionId: sessionId,
              senderType: 'ai',
              senderId: 'assistant',
              content: data.content,
              role: 'assistant',
              createdAt: data.timestamp || new Date().toISOString(),
              metadata: {
                modelUsed: data.model,
                agent: data.agent,
                intent: data.intent,
              },
            };
            handlers.onMessage(message);
          } else if (data.type === 'agent_status' && handlers.onAgentStatus) {
            // Agent status update from LangGraph pipeline
            handlers.onAgentStatus({
              agent: data.agent,
              stage: data.stage,
              message: data.message,
            });
          } else if (data.type === 'stream_chunk' && handlers.onStreamChunk) {
            handlers.onStreamChunk(data.content);
          } else if (data.type === 'error') {
            console.error('Chat error:', data.content);
            handlers.onError?.(new Error(data.content));
          } else if (data.type === 'status') {
            console.log('Chat status:', data.content);
            handlers.onStatus?.(data.content);
          }
        } catch (error) {
          console.error('Failed to parse WebSocket message:', error);
        }
      };

      socket.onerror = (error) => {
        console.error('WebSocket error:', error);
        handlers.onError?.(error);
      };

      socket.onclose = (event) => {
        console.log('WebSocket closed:', event.code, event.reason);
        handlers.onDisconnect?.();
        this.handleReconnect(key, connect);
      };

      return socket;
    };

    const socket = connect();

    this.connections.set(key, {
      socket,
      reconnectAttempts: 0,
      shouldReconnect: true,
    });

    return key;
  }

  /**
   * Connect to deployment WebSocket for status updates
   * Receives status changes and log entries in real-time
   */
  connectDeployment(
    deploymentId: string,
    token: string,
    handlers: {
      onStatus: (status: DeploymentStatus, progress: number, step: string) => void;
      onLog: MessageHandler<string>;
      onError?: ErrorHandler;
      onConnect?: ConnectionHandler;
      onDisconnect?: ConnectionHandler;
    }
  ): string {
    const key = `deployment-${deploymentId}`;

    // Close existing connection if any
    this.disconnect(key);

    const url = `${WS_URL}/api/ws/deployments/${deploymentId}?token=${encodeURIComponent(token)}`;

    const connect = (): WebSocket => {
      const socket = new WebSocket(url);

      socket.onopen = () => {
        const conn = this.connections.get(key);
        if (conn) {
          conn.reconnectAttempts = 0;
        }
        handlers.onConnect?.();
      };

      socket.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);

          if (data.type === 'status' || data.type === 'status_update') {
            // Handle both legacy 'status' and protocol 'status_update' message types
            handlers.onStatus(
              (data.status as DeploymentStatus) || 'in_progress',
              data.progress ?? 0,
              data.current_step || data.currentStep || data.message || ''
            );
            // Also surface the step text as a log line so it appears in LogViewer
            const step = data.current_step || data.currentStep || data.message;
            if (step) {
              handlers.onLog(step);
            }
          } else if (data.type === 'log') {
            handlers.onLog(data.message);
          } else if (data.type === 'error') {
            const errMsg = data.error_message || data.message || 'Deployment error';
            handlers.onLog(`[ERROR] ${errMsg}`);
            handlers.onError?.(new Error(errMsg));
          } else if (data.type === 'completion') {
            const msg = data.message || (data.success ? 'Deployment completed' : 'Deployment failed');
            handlers.onLog(data.success ? `[DONE] ${msg}` : `[FAILED] ${msg}`);
            handlers.onStatus(
              data.success ? 'completed' : 'failed',
              data.success ? 100 : 0,
              msg
            );
          }
        } catch (error) {
          console.error('Failed to parse WebSocket message:', error);
        }
      };

      socket.onerror = (error) => {
        handlers.onError?.(error);
      };

      socket.onclose = () => {
        handlers.onDisconnect?.();
        this.handleReconnect(key, connect);
      };

      return socket;
    };

    const socket = connect();

    this.connections.set(key, {
      socket,
      reconnectAttempts: 0,
      shouldReconnect: true,
    });

    return key;
  }

  /**
   * Handle reconnection with exponential backoff
   * Max 5 attempts, delays: 1s, 2s, 4s, 8s, 16s
   */
  private handleReconnect(key: string, connect: () => WebSocket): void {
    const conn = this.connections.get(key);

    if (!conn || !conn.shouldReconnect) {
      return;
    }

    if (conn.reconnectAttempts >= this.config.maxReconnectAttempts) {
      console.warn(`Max reconnection attempts reached for ${key}`);
      this.connections.delete(key);
      return;
    }

    const delay = calculateBackoffDelay(
      conn.reconnectAttempts,
      this.config.baseDelay,
      this.config.maxDelay
    );

    console.log(`Reconnecting ${key} in ${delay}ms (attempt ${conn.reconnectAttempts + 1})`);

    conn.reconnectTimeout = setTimeout(() => {
      conn.reconnectAttempts++;
      const newSocket = connect();
      conn.socket = newSocket;
    }, delay);
  }

  /**
   * Send a message through a WebSocket connection
   */
  send(key: string, data: unknown): boolean {
    const conn = this.connections.get(key);

    if (!conn || conn.socket.readyState !== WebSocket.OPEN) {
      console.warn(`Cannot send message: connection ${key} is not open`);
      return false;
    }

    try {
      conn.socket.send(JSON.stringify(data));
      return true;
    } catch (error) {
      console.error(`Failed to send message on ${key}:`, error);
      return false;
    }
  }

  /**
   * Disconnect and cleanup WebSocket connection
   */
  disconnect(key: string): void {
    const conn = this.connections.get(key);

    if (!conn) {
      return;
    }

    conn.shouldReconnect = false;

    if (conn.reconnectTimeout) {
      clearTimeout(conn.reconnectTimeout);
    }

    try {
      if (conn.socket.readyState === WebSocket.OPEN) {
        conn.socket.close(1000, 'Client disconnecting');
      } else if (conn.socket.readyState === WebSocket.CONNECTING) {
        // For sockets still connecting, attach a close handler
        // so we close gracefully once the connection opens
        conn.socket.onopen = () => conn.socket.close(1000, 'Client disconnecting');
        // Also null out handlers to prevent stale callbacks
        conn.socket.onmessage = null;
        conn.socket.onerror = null;
        conn.socket.onclose = null;
      }
    } catch {
      // Socket may already be closed
    }

    this.connections.delete(key);
  }

  /**
   * Disconnect all WebSocket connections
   */
  disconnectAll(): void {
    for (const key of this.connections.keys()) {
      this.disconnect(key);
    }
  }

  /**
   * Get connection state for a key
   */
  getConnectionState(key: string): ConnectionState {
    const conn = this.connections.get(key);

    if (!conn) {
      return {
        isConnected: false,
        reconnectAttempts: 0,
      };
    }

    return {
      isConnected: conn.socket.readyState === WebSocket.OPEN,
      reconnectAttempts: conn.reconnectAttempts,
    };
  }

  /**
   * Check if a connection exists and is open
   */
  isConnected(key: string): boolean {
    const conn = this.connections.get(key);
    return conn?.socket.readyState === WebSocket.OPEN;
  }
}

// Export singleton instance
export const wsManager = new WebSocketManager();

// Export class for testing or custom instances
export { WebSocketManager };
