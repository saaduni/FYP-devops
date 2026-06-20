"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { wsManager, calculateBackoffDelay } from "@/lib/websocket";

/**
 * Polling interval when WebSocket is unavailable (5 seconds)
 * Requirements: 8.4 - IF WebSocket is unavailable, THEN THE System SHALL fall back 
 * to polling the API every 5 seconds
 */
const POLL_INTERVAL = 5000;
const MAX_RECONNECT_ATTEMPTS = 5;

export type ConnectionStatus = "connecting" | "connected" | "disconnected" | "polling";

export interface UseWebSocketWithFallbackOptions<T> {
  /** WebSocket URL path (without base URL) */
  wsPath: string;
  /** Function to fetch data for polling fallback */
  pollFn?: () => Promise<T>;
  /** Callback when data is received (from WebSocket or polling) */
  onData?: (data: T) => void;
  /** Callback when an error occurs */
  onError?: (error: Error) => void;
  /** Whether the connection is enabled */
  enabled?: boolean;
  /** Use router.refresh() for polling instead of custom fetch */
  useRouterRefresh?: boolean;
}

export interface UseWebSocketWithFallbackReturn<T> {
  /** Current connection status */
  status: ConnectionStatus;
  /** Whether WebSocket is connected */
  isConnected: boolean;
  /** Whether polling is active */
  isPolling: boolean;
  /** Last data received */
  data: T | null;
  /** Last error */
  error: Error | null;
  /** Number of reconnection attempts */
  reconnectAttempts: number;
  /** Manually trigger reconnection */
  reconnect: () => void;
  /** Send data through WebSocket */
  send: (data: unknown) => boolean;
}

/**
 * Hook for WebSocket connection with automatic polling fallback.
 * Attempts WebSocket connection first, falls back to polling after max reconnect attempts.
 * 
 * Requirements: 
 * - 8.1: WHEN a deployment begins, THE System SHALL establish a WebSocket connection
 * - 8.3: WHEN WebSocket connection is lost, THE System SHALL automatically attempt reconnection
 * - 8.4: IF WebSocket is unavailable, THEN THE System SHALL fall back to polling every 5 seconds
 * 
 * @example
 * ```tsx
 * const { status, isConnected, data } = useWebSocketWithFallback({
 *   wsPath: `/ws/deployments/${deploymentId}`,
 *   pollFn: () => fetchDeploymentStatus(deploymentId),
 *   onData: (status) => handleStatusUpdate(status),
 * });
 * ```
 */
export function useWebSocketWithFallback<T>({
  wsPath,
  pollFn,
  onData,
  onError,
  enabled = true,
  useRouterRefresh = false,
}: UseWebSocketWithFallbackOptions<T>): UseWebSocketWithFallbackReturn<T> {
  const router = useRouter();
  const [status, setStatus] = React.useState<ConnectionStatus>("disconnected");
  const [data, setData] = React.useState<T | null>(null);
  const [error, setError] = React.useState<Error | null>(null);
  const [reconnectAttempts, setReconnectAttempts] = React.useState(0);

  const wsRef = React.useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = React.useRef<ReturnType<typeof setTimeout> | null>(null);
  const pollIntervalRef = React.useRef<ReturnType<typeof setInterval> | null>(null);
  const isMountedRef = React.useRef(true);
  const connectionKeyRef = React.useRef<string | null>(null);

  const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000";

  // Get auth token from cookie
  const getToken = React.useCallback(() => {
    if (typeof document === "undefined") return null;
    return document.cookie
      .split("; ")
      .find((row) => row.startsWith("auth_token="))
      ?.split("=")[1];
  }, []);

  // Start polling fallback
  const startPolling = React.useCallback(() => {
    if (pollIntervalRef.current) return;

    console.log("Starting polling fallback for:", wsPath);
    setStatus("polling");

    const poll = async () => {
      if (useRouterRefresh) {
        router.refresh();
        return;
      }

      if (pollFn) {
        try {
          const result = await pollFn();
          if (isMountedRef.current) {
            setData(result);
            setError(null);
            onData?.(result);
          }
        } catch (err) {
          const error = err instanceof Error ? err : new Error("Polling failed");
          if (isMountedRef.current) {
            setError(error);
            onError?.(error);
          }
        }
      }
    };

    // Poll immediately
    poll();

    // Then poll at interval
    pollIntervalRef.current = setInterval(poll, POLL_INTERVAL);
  }, [wsPath, pollFn, onData, onError, router, useRouterRefresh]);

  // Stop polling
  const stopPolling = React.useCallback(() => {
    if (pollIntervalRef.current) {
      clearInterval(pollIntervalRef.current);
      pollIntervalRef.current = null;
    }
  }, []);

  // Handle WebSocket message
  const handleMessage = React.useCallback(
    (event: MessageEvent) => {
      try {
        const parsedData = JSON.parse(event.data) as T;
        if (isMountedRef.current) {
          setData(parsedData);
          onData?.(parsedData);
        }
      } catch (err) {
        console.error("Failed to parse WebSocket message:", err);
      }
    },
    [onData]
  );

  // Connect to WebSocket
  const connect = React.useCallback(() => {
    const token = getToken();
    if (!token) {
      console.warn("No auth token available for WebSocket connection");
      startPolling();
      return;
    }

    setStatus("connecting");

    try {
      const url = `${WS_URL}${wsPath}?token=${encodeURIComponent(token)}`;
      const ws = new WebSocket(url);

      ws.onopen = () => {
        if (isMountedRef.current) {
          setStatus("connected");
          setReconnectAttempts(0);
          setError(null);
          stopPolling();
        }
        console.log("WebSocket connected:", wsPath);
      };

      ws.onmessage = handleMessage;

      ws.onerror = (event) => {
        console.error("WebSocket error:", event);
        if (isMountedRef.current) {
          setError(new Error("WebSocket connection error"));
          onError?.(new Error("WebSocket connection error"));
        }
      };

      ws.onclose = () => {
        wsRef.current = null;
        
        if (!isMountedRef.current) return;

        setStatus("disconnected");

        // Attempt reconnection with exponential backoff
        if (reconnectAttempts < MAX_RECONNECT_ATTEMPTS) {
          const delay = calculateBackoffDelay(reconnectAttempts);
          console.log(
            `Reconnecting WebSocket in ${delay}ms (attempt ${reconnectAttempts + 1})`
          );

          reconnectTimeoutRef.current = setTimeout(() => {
            if (isMountedRef.current) {
              setReconnectAttempts((prev) => prev + 1);
              connect();
            }
          }, delay);
        } else {
          console.warn("Max reconnection attempts reached, falling back to polling");
          startPolling();
        }
      };

      wsRef.current = ws;
    } catch (err) {
      console.error("Failed to create WebSocket connection:", err);
      startPolling();
    }
  }, [
    getToken,
    wsPath,
    WS_URL,
    handleMessage,
    onError,
    reconnectAttempts,
    startPolling,
    stopPolling,
  ]);

  // Manual reconnect
  const reconnect = React.useCallback(() => {
    // Close existing connection
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }

    // Clear any pending reconnect
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current);
      reconnectTimeoutRef.current = null;
    }

    // Stop polling
    stopPolling();

    // Reset attempts and connect
    setReconnectAttempts(0);
    connect();
  }, [connect, stopPolling]);

  // Send data through WebSocket
  const send = React.useCallback((data: unknown): boolean => {
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
      console.warn("Cannot send: WebSocket is not connected");
      return false;
    }

    try {
      wsRef.current.send(JSON.stringify(data));
      return true;
    } catch (err) {
      console.error("Failed to send WebSocket message:", err);
      return false;
    }
  }, []);

  // Initialize connection
  React.useEffect(() => {
    isMountedRef.current = true;

    if (enabled) {
      connect();
    }

    return () => {
      isMountedRef.current = false;

      // Cleanup WebSocket
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }

      // Cleanup reconnect timeout
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current);
        reconnectTimeoutRef.current = null;
      }

      // Cleanup polling
      stopPolling();
    };
  }, [enabled, connect, stopPolling]);

  return {
    status,
    isConnected: status === "connected",
    isPolling: status === "polling",
    data,
    error,
    reconnectAttempts,
    reconnect,
    send,
  };
}

export default useWebSocketWithFallback;
