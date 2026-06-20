'use client';

import * as React from 'react';
import {
  useWebSocketWithFallback,
  type ConnectionStatus,
} from './useWebSocketWithFallback';

export interface ApplicationEventMessage {
  type: string;
  app_id?: string;
  deployment_id?: string;
  status?: string;
  progress?: number;
  current_step?: string;
  trigger?: string;
  success?: boolean;
  timestamp?: string;
  variables_count?: number;
  secrets_count?: number;
  deployment_mode?: string;
  additional_data?: Record<string, unknown>;
}

interface UseApplicationEventsOptions {
  appId: string;
  enabled?: boolean;
  onEvent?: (event: ApplicationEventMessage) => void;
}

interface UseApplicationEventsReturn {
  connectionStatus: ConnectionStatus;
  lastEvent: ApplicationEventMessage | null;
  reconnect: () => void;
  isConnected: boolean;
}

/**
 * Lightweight app-scoped websocket hook for application detail pages.
 * Streams high-level events like env-var saves and deployment lifecycle
 * changes from `/api/ws/applications/{appId}`.
 */
export function useApplicationEvents({
  appId,
  enabled = true,
  onEvent,
}: UseApplicationEventsOptions): UseApplicationEventsReturn {
  const [lastEvent, setLastEvent] = React.useState<ApplicationEventMessage | null>(null);

  const { status, reconnect, isConnected } = useWebSocketWithFallback<ApplicationEventMessage>({
    wsPath: `/api/ws/applications/${appId}`,
    enabled,
    onData: (event) => {
      setLastEvent(event);
      onEvent?.(event);
    },
    onError: (error) => {
      console.warn('Application event stream error:', error);
    },
  });

  return {
    connectionStatus: status,
    lastEvent,
    reconnect,
    isConnected,
  };
}
