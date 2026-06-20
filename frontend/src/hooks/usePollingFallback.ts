"use client";

import * as React from "react";
import { useRouter } from "next/navigation";

/**
 * Default polling interval in milliseconds (5 seconds)
 * Requirements: 8.4 - IF WebSocket is unavailable, THEN THE System SHALL fall back 
 * to polling the API every 5 seconds
 */
const DEFAULT_POLL_INTERVAL = 5000;

export interface UsePollingFallbackOptions<T> {
  /** Function to fetch data */
  fetchFn: () => Promise<T>;
  /** Callback when data is received */
  onData?: (data: T) => void;
  /** Callback when an error occurs */
  onError?: (error: Error) => void;
  /** Polling interval in milliseconds (default: 5000) */
  interval?: number;
  /** Whether polling is enabled */
  enabled?: boolean;
  /** Whether to use router.refresh() instead of custom fetch */
  useRouterRefresh?: boolean;
}

export interface UsePollingFallbackReturn<T> {
  /** Current data */
  data: T | null;
  /** Whether polling is active */
  isPolling: boolean;
  /** Last error that occurred */
  error: Error | null;
  /** Start polling */
  startPolling: () => void;
  /** Stop polling */
  stopPolling: () => void;
  /** Manually trigger a fetch */
  refetch: () => Promise<void>;
}

/**
 * Hook for polling data as a fallback when WebSocket is unavailable.
 * Polls the API every 5 seconds by default.
 * 
 * Requirements: 8.4 - IF WebSocket is unavailable, THEN THE System SHALL fall back 
 * to polling the API every 5 seconds
 * 
 * @example
 * ```tsx
 * const { data, isPolling, startPolling, stopPolling } = usePollingFallback({
 *   fetchFn: () => fetchDeploymentStatus(deploymentId),
 *   onData: (status) => setDeploymentStatus(status),
 *   enabled: !isWebSocketConnected,
 * });
 * ```
 */
export function usePollingFallback<T>({
  fetchFn,
  onData,
  onError,
  interval = DEFAULT_POLL_INTERVAL,
  enabled = true,
  useRouterRefresh = false,
}: UsePollingFallbackOptions<T>): UsePollingFallbackReturn<T> {
  const router = useRouter();
  const [data, setData] = React.useState<T | null>(null);
  const [error, setError] = React.useState<Error | null>(null);
  const [isPolling, setIsPolling] = React.useState(false);
  
  const intervalRef = React.useRef<ReturnType<typeof setInterval> | null>(null);
  const isMountedRef = React.useRef(true);

  const fetchData = React.useCallback(async () => {
    if (useRouterRefresh) {
      router.refresh();
      return;
    }

    try {
      const result = await fetchFn();
      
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
  }, [fetchFn, onData, onError, router, useRouterRefresh]);

  const startPolling = React.useCallback(() => {
    if (intervalRef.current) return;

    setIsPolling(true);
    
    // Fetch immediately
    fetchData();
    
    // Then poll at interval
    intervalRef.current = setInterval(fetchData, interval);
  }, [fetchData, interval]);

  const stopPolling = React.useCallback(() => {
    if (intervalRef.current) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
    setIsPolling(false);
  }, []);

  const refetch = React.useCallback(async () => {
    await fetchData();
  }, [fetchData]);

  // Start/stop polling based on enabled prop
  React.useEffect(() => {
    if (enabled) {
      startPolling();
    } else {
      stopPolling();
    }

    return () => {
      stopPolling();
    };
  }, [enabled, startPolling, stopPolling]);

  // Track mounted state
  React.useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  return {
    data,
    isPolling,
    error,
    startPolling,
    stopPolling,
    refetch,
  };
}

/**
 * Simplified hook for router-based polling.
 * Uses Next.js router.refresh() to update server components.
 * 
 * @example
 * ```tsx
 * const { isPolling, startPolling, stopPolling } = useRouterPolling({
 *   enabled: !isWebSocketConnected,
 * });
 * ```
 */
export function useRouterPolling(options: {
  interval?: number;
  enabled?: boolean;
} = {}) {
  const { interval = DEFAULT_POLL_INTERVAL, enabled = true } = options;
  const router = useRouter();
  const [isPolling, setIsPolling] = React.useState(false);
  const intervalRef = React.useRef<ReturnType<typeof setInterval> | null>(null);

  const startPolling = React.useCallback(() => {
    if (intervalRef.current) return;

    setIsPolling(true);
    intervalRef.current = setInterval(() => {
      router.refresh();
    }, interval);
  }, [interval, router]);

  const stopPolling = React.useCallback(() => {
    if (intervalRef.current) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
    setIsPolling(false);
  }, []);

  React.useEffect(() => {
    if (enabled) {
      startPolling();
    } else {
      stopPolling();
    }

    return () => {
      stopPolling();
    };
  }, [enabled, startPolling, stopPolling]);

  return {
    isPolling,
    startPolling,
    stopPolling,
  };
}

export default usePollingFallback;
