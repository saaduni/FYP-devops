"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { AlertCircle, Wifi, WifiOff } from "lucide-react";
import type { Deployment, DeploymentStatus } from "@/types";

/**
 * Polling interval when WebSocket is unavailable (5 seconds)
 * Requirements: 8.4 - IF WebSocket is unavailable, THEN THE System SHALL fall back 
 * to polling the API every 5 seconds
 */
const POLL_INTERVAL = 5000;


export interface DeploymentPollingFallbackProps {
  /** Deployment ID to poll */
  deploymentId: string;
  /** Whether WebSocket is connected (disables polling when true) */
  isWebSocketConnected?: boolean;
  /** Callback when deployment status changes */
  onStatusChange?: (status: DeploymentStatus, progress: number, step: string) => void;
  /** Callback when logs are received */
  onLogs?: (logs: string[]) => void;
  /** Show connection status indicator */
  showStatusIndicator?: boolean;
}

/**
 * Deployment polling fallback component.
 * Polls the deployment API every 5 seconds when WebSocket is unavailable.
 * 
 * Requirements: 8.4 - IF WebSocket is unavailable, THEN THE System SHALL fall back 
 * to polling the API every 5 seconds
 * 
 * @example
 * ```tsx
 * <DeploymentPollingFallback
 *   deploymentId={deployment.deploymentId}
 *   isWebSocketConnected={wsConnected}
 *   onStatusChange={(status, progress, step) => {
 *     setDeploymentStatus(status);
 *     setProgress(progress);
 *   }}
 * />
 * ```
 */
export function DeploymentPollingFallback({
  deploymentId,
  isWebSocketConnected = false,
  onStatusChange,
  onLogs,
  showStatusIndicator = false,
}: DeploymentPollingFallbackProps) {
  const router = useRouter();
  const [isPolling, setIsPolling] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [lastPollTime, setLastPollTime] = React.useState<Date | null>(null);
  
  const intervalRef = React.useRef<ReturnType<typeof setInterval> | null>(null);
  const isMountedRef = React.useRef(true);

  // Get auth token from cookie
  const getToken = React.useCallback(() => {
    if (typeof document === "undefined") return null;
    return document.cookie
      .split("; ")
      .find((row) => row.startsWith("auth_token="))
      ?.split("=")[1];
  }, []);

  // Fetch deployment status
  const fetchDeploymentStatus = React.useCallback(async () => {
    const token = getToken();
    if (!token) {
      setError("Authentication required");
      return;
    }

    try {
      const response = await fetch(`/api/deployments/${deploymentId}`, {
        credentials: 'include',
      });

      if (!response.ok) {
        throw new Error(`Failed to fetch deployment: ${response.status}`);
      }

      const deployment: Deployment = await response.json();

      if (isMountedRef.current) {
        setError(null);
        setLastPollTime(new Date());
        onStatusChange?.(deployment.status, deployment.progress, deployment.currentStep);
      }
    } catch (err) {
      if (isMountedRef.current) {
        setError(err instanceof Error ? err.message : "Polling failed");
      }
    }
  }, [deploymentId, getToken, onStatusChange]);

  // Fetch deployment logs
  const fetchDeploymentLogs = React.useCallback(async () => {
    if (!onLogs) return;

    const token = getToken();
    if (!token) return;

    try {
      const response = await fetch(`/api/deployments/${deploymentId}/logs`, {
        credentials: 'include',
      });

      if (!response.ok) return;

      const logs: string[] = await response.json();

      if (isMountedRef.current) {
        onLogs(logs);
      }
    } catch {
      // Silently fail for logs - status is more important
    }
  }, [deploymentId, getToken, onLogs]);

  // Combined poll function
  const poll = React.useCallback(async () => {
    await Promise.all([fetchDeploymentStatus(), fetchDeploymentLogs()]);
    
    // Also refresh server components
    router.refresh();
  }, [fetchDeploymentStatus, fetchDeploymentLogs, router]);

  // Start polling
  const startPolling = React.useCallback(() => {
    if (intervalRef.current) return;

    console.log(`Starting deployment polling for ${deploymentId}`);
    setIsPolling(true);

    // Poll immediately
    poll();

    // Then poll at interval
    intervalRef.current = setInterval(poll, POLL_INTERVAL);
  }, [deploymentId, poll]);

  // Stop polling
  const stopPolling = React.useCallback(() => {
    if (intervalRef.current) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
    setIsPolling(false);
  }, []);

  // Start/stop polling based on WebSocket connection status
  React.useEffect(() => {
    isMountedRef.current = true;

    if (!isWebSocketConnected) {
      startPolling();
    } else {
      stopPolling();
    }

    return () => {
      isMountedRef.current = false;
      stopPolling();
    };
  }, [isWebSocketConnected, startPolling, stopPolling]);

  // Render status indicator if enabled
  if (!showStatusIndicator) {
    return null;
  }

  return (
    <div className="flex items-center gap-2 text-xs text-[var(--text-tertiary)]">
      {isWebSocketConnected ? (
        <>
          <Wifi className="h-3 w-3 text-[var(--status-success)]" aria-hidden="true" />
          <span>Real-time updates</span>
        </>
      ) : isPolling ? (
        <>
          <WifiOff className="h-3 w-3 text-[var(--status-warning)]" aria-hidden="true" />
          <span>
            Polling every 5s
            {lastPollTime && (
              <span className="ml-1">
                (last: {lastPollTime.toLocaleTimeString()})
              </span>
            )}
          </span>
        </>
      ) : null}
      
      {error && (
        <span className="flex items-center gap-1 text-[var(--status-error)]">
          <AlertCircle className="h-3 w-3" aria-hidden="true" />
          {error}
        </span>
      )}
    </div>
  );
}

DeploymentPollingFallback.displayName = "DeploymentPollingFallback";

export default DeploymentPollingFallback;
