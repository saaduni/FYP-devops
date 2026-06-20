'use client';

import * as React from 'react';
import { useRouter } from 'next/navigation';

const WS_URL = process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000';
const POLL_INTERVAL = 5000; // 5 seconds fallback polling

interface DashboardUpdate {
  type: 'deployment_status' | 'deployment_created' | 'application_updated';
  data: unknown;
}

/**
 * Dashboard real-time updates component
 * Connects to WebSocket for deployment status updates
 * Falls back to polling if WebSocket is unavailable
 * Requirements: 3.6, 8.1
 */
export function DashboardRealtime() {
  const router = useRouter();
  const wsRef = React.useRef<WebSocket | null>(null);
  const reconnectAttemptsRef = React.useRef(0);
  const reconnectTimeoutRef = React.useRef<ReturnType<typeof setTimeout> | null>(null);
  const pollIntervalRef = React.useRef<ReturnType<typeof setInterval> | null>(null);

  const maxReconnectAttempts = 5;

  // Get auth token from cookie
  const getToken = React.useCallback(() => {
    if (typeof document === 'undefined') return null;
    return document.cookie
      .split('; ')
      .find((row) => row.startsWith('auth_token='))
      ?.split('=')[1];
  }, []);

  // Handle incoming WebSocket messages
  const handleMessage = React.useCallback(
    (event: MessageEvent) => {
      try {
        const update: DashboardUpdate = JSON.parse(event.data);

        switch (update.type) {
          case 'deployment_status':
          case 'deployment_created':
          case 'application_updated':
            // Refresh the page data using Next.js router
            router.refresh();
            break;
          default:
            console.log('Unknown dashboard update type:', update.type);
        }
      } catch (error) {
        console.error('Failed to parse dashboard WebSocket message:', error);
      }
    },
    [router]
  );

  // Start polling as fallback
  const startPolling = React.useCallback(() => {
    if (pollIntervalRef.current) return;

    console.log('Starting dashboard polling fallback');
    pollIntervalRef.current = setInterval(() => {
      router.refresh();
    }, POLL_INTERVAL);
  }, [router]);

  // Stop polling
  const stopPolling = React.useCallback(() => {
    if (pollIntervalRef.current) {
      clearInterval(pollIntervalRef.current);
      pollIntervalRef.current = null;
    }
  }, []);

  // Handle reconnection with exponential backoff
  const handleReconnect = React.useCallback(() => {
    if (reconnectAttemptsRef.current >= maxReconnectAttempts) {
      console.warn('Max WebSocket reconnection attempts reached, falling back to polling');
      startPolling();
      return;
    }

    const delay = Math.min(1000 * Math.pow(2, reconnectAttemptsRef.current), 16000);
    console.log(
      `Reconnecting dashboard WebSocket in ${delay}ms (attempt ${reconnectAttemptsRef.current + 1})`
    );

    reconnectTimeoutRef.current = setTimeout(() => {
      reconnectAttemptsRef.current++;
      // Will be called from connect
    }, delay);
  }, [startPolling]);

  // Connect to WebSocket
  const connect = React.useCallback(() => {
    const token = getToken();
    if (!token) {
      console.warn('No auth token available for WebSocket connection');
      startPolling();
      return;
    }

    try {
      const ws = new WebSocket(
        `${WS_URL}/ws/dashboard?token=${encodeURIComponent(token)}`
      );

      ws.onopen = () => {
        reconnectAttemptsRef.current = 0;
        stopPolling();
        console.log('Dashboard WebSocket connected');
      };

      ws.onmessage = handleMessage;

      ws.onerror = (error) => {
        console.error('Dashboard WebSocket error:', error);
      };

      ws.onclose = () => {
        wsRef.current = null;
        handleReconnect();
      };

      wsRef.current = ws;
    } catch (error) {
      console.error('Failed to create WebSocket connection:', error);
      startPolling();
    }
  }, [getToken, handleMessage, handleReconnect, startPolling, stopPolling]);

  // Initialize connection on mount
  React.useEffect(() => {
    connect();

    return () => {
      // Cleanup on unmount
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current);
      }
      stopPolling();
    };
  }, [connect, stopPolling]);

  // This component doesn't render anything visible
  // It just manages the WebSocket connection for real-time updates
  return null;
}

DashboardRealtime.displayName = 'DashboardRealtime';
