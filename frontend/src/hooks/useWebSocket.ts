/**
 * useWebSocket - Custom React hook for WebSocket connections with reconnection logic
 * 
 * Features:
 * - Automatic reconnection with exponential backoff
 * - JWT token authentication
 * - Connection state management
 * - Message queue for offline messages
 * - Subscription management
 * - Message validation
 */

import { useEffect, useRef, useState, useCallback } from 'react';
import { useAuth } from '@/contexts/AuthContext';

export type ConnectionState = 'connecting' | 'connected' | 'disconnected' | 'error';

export interface WebSocketMessage {
  type: string;
  timestamp: string;
  [key: string]: any;
}

export interface DeploymentUpdate {
  type: 'status_update';
  deployment_id: string;
  status: string;
  progress: number;
  current_step: string;
  timestamp: string;
  additional_data?: Record<string, any>;
}

export interface ErrorMessage {
  type: 'error';
  deployment_id: string;
  error_code: string;
  error_message: string;
  timestamp: string;
  details?: Record<string, any>;
}

export interface CompletionMessage {
  type: 'completion';
  deployment_id: string;
  success: boolean;
  message: string;
  timestamp: string;
  result?: Record<string, any>;
}

interface UseWebSocketOptions {
  deploymentId: string;
  onMessage?: (message: WebSocketMessage) => void;
  onStatusUpdate?: (update: DeploymentUpdate) => void;
  onError?: (error: ErrorMessage) => void;
  onCompletion?: (completion: CompletionMessage) => void;
  onConnectionChange?: (state: ConnectionState) => void;
  maxReconnectAttempts?: number;
  baseReconnectDelay?: number;
}

interface UseWebSocketReturn {
  connectionState: ConnectionState;
  lastMessage: WebSocketMessage | null;
  sendMessage: (message: any) => void;
  reconnect: () => void;
  disconnect: () => void;
  reconnectAttempts: number;
}

const WEBSOCKET_URL = process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000/api/ws';
const MAX_RECONNECT_ATTEMPTS = 5;
const BASE_RECONNECT_DELAY = 1000; // 1 second
const MAX_RECONNECT_DELAY = 16000; // 16 seconds

export function useWebSocket({
  deploymentId,
  onMessage,
  onStatusUpdate,
  onError,
  onCompletion,
  onConnectionChange,
  maxReconnectAttempts = MAX_RECONNECT_ATTEMPTS,
  baseReconnectDelay = BASE_RECONNECT_DELAY,
}: UseWebSocketOptions): UseWebSocketReturn {
  const { user } = useAuth();

  // Get auth token from cookies (consistent with other components)
  const getToken = useCallback((): string | null => {
    if (typeof document === 'undefined') return null;
    return document.cookie
      .split('; ')
      .find(row => row.startsWith('auth_token='))
      ?.split('=')[1] || null;
  }, []);

  const [connectionState, setConnectionState] = useState<ConnectionState>('disconnected');
  const [lastMessage, setLastMessage] = useState<WebSocketMessage | null>(null);
  const [reconnectAttempts, setReconnectAttempts] = useState(0);

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const messageQueueRef = useRef<any[]>([]);
  const subscriptionsRef = useRef<Set<string>>(new Set([deploymentId]));
  const isManualDisconnectRef = useRef(false);
  const pingIntervalRef = useRef<NodeJS.Timeout | null>(null);

  // Validate incoming message structure
  const validateMessage = useCallback((message: any): boolean => {
    if (!message || typeof message !== 'object') {
      console.warn('[WebSocket] Invalid message: not an object', message);
      return false;
    }

    if (!message.type || typeof message.type !== 'string') {
      console.warn('[WebSocket] Invalid message: missing or invalid type', message);
      return false;
    }

    if (!message.timestamp || typeof message.timestamp !== 'string') {
      console.warn('[WebSocket] Invalid message: missing or invalid timestamp', message);
      return false;
    }

    return true;
  }, []);

  // Handle incoming messages
  const handleMessage = useCallback((event: MessageEvent) => {
    try {
      const message = JSON.parse(event.data);

      // Validate message structure
      if (!validateMessage(message)) {
        console.error('[WebSocket] Discarding invalid message');
        return;
      }

      setLastMessage(message);

      // Call generic message handler
      if (onMessage) {
        onMessage(message);
      }

      // Call specific handlers based on message type
      switch (message.type) {
        case 'status_update':
          if (onStatusUpdate) {
            onStatusUpdate(message as DeploymentUpdate);
          }
          break;

        case 'error':
          if (onError) {
            onError(message as ErrorMessage);
          }
          break;

        case 'completion':
          if (onCompletion) {
            onCompletion(message as CompletionMessage);
          }
          break;

        case 'pong':
          // Keepalive response, no action needed
          break;

        case 'connection':
          console.log('[WebSocket] Connection confirmed:', message.message);
          break;

        case 'warning':
          console.warn('[WebSocket] Warning:', message.message);
          break;

        default:
          console.log('[WebSocket] Unknown message type:', message.type);
      }
    } catch (error) {
      console.error('[WebSocket] Error parsing message:', error);
    }
  }, [validateMessage, onMessage, onStatusUpdate, onError, onCompletion]);

  // Calculate reconnect delay with exponential backoff
  const getReconnectDelay = useCallback((attempt: number): number => {
    const delay = Math.min(
      baseReconnectDelay * Math.pow(2, attempt),
      MAX_RECONNECT_DELAY
    );
    return delay;
  }, [baseReconnectDelay]);

  // Send queued messages
  const flushMessageQueue = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN && messageQueueRef.current.length > 0) {
      console.log(`[WebSocket] Flushing ${messageQueueRef.current.length} queued messages`);

      while (messageQueueRef.current.length > 0) {
        const message = messageQueueRef.current.shift();
        try {
          wsRef.current.send(JSON.stringify(message));
        } catch (error) {
          console.error('[WebSocket] Error sending queued message:', error);
          // Re-queue the message
          messageQueueRef.current.unshift(message);
          break;
        }
      }
    }
  }, []);

  // Re-establish subscriptions after reconnection
  const resubscribe = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      subscriptionsRef.current.forEach((subDeploymentId) => {
        const subscribeMessage = {
          type: 'subscription',
          action: 'subscribe',
          deployment_id: subDeploymentId,
        };

        try {
          wsRef.current?.send(JSON.stringify(subscribeMessage));
          console.log(`[WebSocket] Re-subscribed to deployment: ${subDeploymentId}`);
        } catch (error) {
          console.error('[WebSocket] Error re-subscribing:', error);
        }
      });
    }
  }, []);

  // Start ping interval for keepalive
  const startPingInterval = useCallback(() => {
    if (pingIntervalRef.current) {
      clearInterval(pingIntervalRef.current);
    }

    pingIntervalRef.current = setInterval(() => {
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        try {
          wsRef.current.send(JSON.stringify({ type: 'ping' }));
        } catch (error) {
          console.error('[WebSocket] Error sending ping:', error);
        }
      }
    }, 30000); // Ping every 30 seconds
  }, []);

  // Stop ping interval
  const stopPingInterval = useCallback(() => {
    if (pingIntervalRef.current) {
      clearInterval(pingIntervalRef.current);
      pingIntervalRef.current = null;
    }
  }, []);

  // Connect to WebSocket
  const connect = useCallback(async () => {
    // Don't connect if manually disconnected
    if (isManualDisconnectRef.current) {
      return;
    }

    // Don't connect if already connecting or connected
    if (wsRef.current?.readyState === WebSocket.CONNECTING ||
      wsRef.current?.readyState === WebSocket.OPEN) {
      return;
    }

    // Check if we've exceeded max reconnect attempts
    if (reconnectAttempts >= maxReconnectAttempts) {
      console.error('[WebSocket] Max reconnect attempts reached');
      setConnectionState('error');
      if (onConnectionChange) {
        onConnectionChange('error');
      }
      return;
    }

    try {
      setConnectionState('connecting');
      if (onConnectionChange) {
        onConnectionChange('connecting');
      }

      // Get JWT token
      const token = getToken();
      if (!token) {
        throw new Error('No authentication token available');
      }

      // Construct WebSocket URL with token
      const wsUrl = `${WEBSOCKET_URL}/deployments/${deploymentId}?token=${token}`;

      console.log('[WebSocket] Connecting to:', wsUrl.replace(token, '***'));

      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        console.log('[WebSocket] Connected');
        setConnectionState('connected');
        setReconnectAttempts(0);

        if (onConnectionChange) {
          onConnectionChange('connected');
        }

        // Flush queued messages
        flushMessageQueue();

        // Re-establish subscriptions
        resubscribe();

        // Start keepalive ping
        startPingInterval();
      };

      ws.onmessage = handleMessage;

      ws.onerror = (error) => {
        console.error('[WebSocket] Error:', error);
        setConnectionState('error');
        if (onConnectionChange) {
          onConnectionChange('error');
        }
      };

      ws.onclose = (event) => {
        console.log('[WebSocket] Closed:', event.code, event.reason);
        setConnectionState('disconnected');
        stopPingInterval();

        if (onConnectionChange) {
          onConnectionChange('disconnected');
        }

        // Attempt reconnection if not manually disconnected
        if (!isManualDisconnectRef.current && reconnectAttempts < maxReconnectAttempts) {
          const delay = getReconnectDelay(reconnectAttempts);
          console.log(`[WebSocket] Reconnecting in ${delay}ms (attempt ${reconnectAttempts + 1}/${maxReconnectAttempts})`);

          setReconnectAttempts(prev => prev + 1);

          reconnectTimeoutRef.current = setTimeout(() => {
            connect();
          }, delay);
        }
      };

    } catch (error) {
      console.error('[WebSocket] Connection error:', error);
      setConnectionState('error');
      if (onConnectionChange) {
        onConnectionChange('error');
      }

      // Attempt reconnection
      if (reconnectAttempts < maxReconnectAttempts) {
        const delay = getReconnectDelay(reconnectAttempts);
        setReconnectAttempts(prev => prev + 1);

        reconnectTimeoutRef.current = setTimeout(() => {
          connect();
        }, delay);
      }
    }
  }, [
    deploymentId,
    reconnectAttempts,
    maxReconnectAttempts,
    getToken,
    handleMessage,
    flushMessageQueue,
    resubscribe,
    startPingInterval,
    stopPingInterval,
    getReconnectDelay,
    onConnectionChange,
  ]);

  // Send message
  const sendMessage = useCallback((message: any) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      try {
        wsRef.current.send(JSON.stringify(message));
      } catch (error) {
        console.error('[WebSocket] Error sending message:', error);
        // Queue message for retry
        messageQueueRef.current.push(message);
      }
    } else {
      // Queue message if not connected
      console.log('[WebSocket] Queueing message (not connected)');
      messageQueueRef.current.push(message);
    }
  }, []);

  // Manual reconnect
  const reconnect = useCallback(() => {
    console.log('[WebSocket] Manual reconnect requested');
    isManualDisconnectRef.current = false;
    setReconnectAttempts(0);

    // Close existing connection
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }

    // Clear any pending reconnect timeout
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current);
      reconnectTimeoutRef.current = null;
    }

    // Connect
    connect();
  }, [connect]);

  // Manual disconnect
  const disconnect = useCallback(() => {
    console.log('[WebSocket] Manual disconnect requested');
    isManualDisconnectRef.current = true;

    // Clear reconnect timeout
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current);
      reconnectTimeoutRef.current = null;
    }

    // Stop ping interval
    stopPingInterval();

    // Close connection
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }

    setConnectionState('disconnected');
    if (onConnectionChange) {
      onConnectionChange('disconnected');
    }
  }, [stopPingInterval, onConnectionChange]);

  // Connect on mount and when deploymentId changes
  useEffect(() => {
    if (user && deploymentId) {
      connect();
    }

    // Cleanup on unmount
    return () => {
      isManualDisconnectRef.current = true;

      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current);
      }

      stopPingInterval();

      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [user, deploymentId, connect, stopPingInterval]);

  return {
    connectionState,
    lastMessage,
    sendMessage,
    reconnect,
    disconnect,
    reconnectAttempts,
  };
}
