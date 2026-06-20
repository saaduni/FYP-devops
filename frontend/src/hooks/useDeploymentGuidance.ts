'use client';

import { useState, useEffect, useRef, useCallback } from 'react';

interface SuggestedEnvVar {
  key: string;
  required: boolean;
  description: string;
}

interface DeployableComponent {
  id: string;
  name: string;
  framework: string;
  path: string;
  buildCommand?: string;
  startCommand?: string;
  port?: number;
  hasApi?: boolean;
  hasDatabase?: boolean;
  envVariables?: string[];
  database?: string;
  suggestedEnvVars?: SuggestedEnvVar[];
}

interface DeploymentGuidance {
  guidance_type: 'not_deployable' | 'component_selector' | 'deploy_ready';
  system_prompt: string;
  display_prompt: string;  // Clean version for display
  show_deploy_button: boolean;
  components: DeployableComponent[];
  analysis_version: string;
}

interface UseDeploymentGuidanceResult {
  guidance: DeploymentGuidance | null;
  isLoading: boolean;
  error: string | null;
  analysisStatus: string | null;
  refetch: (selectedComponent?: string) => Promise<void>;
}

/**
 * Hook to fetch deployment guidance for an application
 * 
 * This implements Phase 3 logic:
 * - Polls for analysis completion
 * - Fetches guidance from backend
 * - Handles component selection
 * - Manages loading and error states
 */
export function useDeploymentGuidance(
  appId: string | null,
  selectedComponent?: string
): UseDeploymentGuidanceResult {
  const [guidance, setGuidance] = useState<DeploymentGuidance | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [analysisStatus, setAnalysisStatus] = useState<string | null>(null);
  const pollTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const activeRequestRef = useRef(0);
  const pollCountRef = useRef(0);

  const clearPendingPoll = useCallback(() => {
    if (pollTimeoutRef.current) {
      clearTimeout(pollTimeoutRef.current);
      pollTimeoutRef.current = null;
    }
  }, []);

  const fetchGuidance = useCallback(async (componentId?: string) => {
    if (!appId) {
      setIsLoading(false);
      return;
    }

    clearPendingPoll();
    const requestId = ++activeRequestRef.current;
    setIsLoading(true);
    setError(null);

    try {
      // First check analysis status
      // Use relative URL so the request goes through the Next.js proxy
      // (`/api/applications/[...path]/route.ts`) which forwards the auth_token
      // cookie as a Bearer header. Hitting the backend directly fails because
      // the cookie is scoped to the frontend origin.
      const statusUrl = `/api/applications/${appId}/analysis/status`;
      const statusResponse = await fetch(statusUrl, {
        credentials: 'include',
      });

      let currentStatus = 'UNKNOWN';
      
      if (statusResponse.ok) {
        const statusData = await statusResponse.json();
        console.log('Analysis status:', statusData);
        currentStatus = statusData.status;
        setAnalysisStatus(currentStatus);

        // If analysis is still in progress, keep polling with backoff
        if (currentStatus === 'IN_PROGRESS' || currentStatus === 'PENDING') {
          pollCountRef.current += 1;
          const delay = Math.min(5000 + pollCountRef.current * 3000, 20000);
          console.log(`Analysis in progress, polling again in ${delay / 1000}s...`);
          pollTimeoutRef.current = setTimeout(() => {
            void fetchGuidance(componentId);
          }, delay);
          return;
        }

        // If analysis failed, show error
        if (currentStatus === 'FAILED') {
          setError('Code analysis failed. Please try again.');
          setIsLoading(false);
          return;
        }
        
        // If status is UNKNOWN, the analysis hasn't started yet - keep polling with backoff
        if (currentStatus === 'UNKNOWN') {
          pollCountRef.current += 1;
          const delay = Math.min(5000 + pollCountRef.current * 3000, 20000);
          console.log(`Analysis status unknown, polling again in ${delay / 1000}s...`);
          pollTimeoutRef.current = setTimeout(() => {
            void fetchGuidance(componentId);
          }, delay);
          return;
        }
      } else if (statusResponse.status === 500) {
        // Backend error - stop polling and show error
        setError('Server error checking analysis status. Please refresh the page.');
        setIsLoading(false);
        return;
      }

      // Analysis is complete, fetch guidance
      // Route through the Next.js proxy so the auth_token cookie is forwarded
      // as a Bearer header to the backend.
      const url = componentId
        ? `/api/applications/${appId}/deployment-guidance?selected_component=${encodeURIComponent(componentId)}`
        : `/api/applications/${appId}/deployment-guidance`;

      const response = await fetch(url, {
        credentials: 'include',
      });

      if (!response.ok) {
        // If 404, check if we should retry
        if (response.status === 404) {
          // Don't retry if analysis is already complete - the data is just missing
          if (currentStatus === 'COMPLETED') {
            setError('Code analysis data not found. Please try re-analyzing the application.');
            setIsLoading(false);
            return;
          }
          setError('Waiting for analysis to complete...');
          pollCountRef.current += 1;
          const delay = Math.min(5000 + pollCountRef.current * 3000, 20000);
          pollTimeoutRef.current = setTimeout(() => {
            void fetchGuidance(componentId);
          }, delay);
          return;
        }
        throw new Error(`Failed to fetch guidance: ${response.status}`);
      }

      const data = await response.json();
      if (requestId !== activeRequestRef.current) {
        return;
      }
      // If analysis is still pending, keep polling with backoff
      if (data.status === 'analysis_pending') {
        pollCountRef.current += 1;
        const delay = Math.min(5000 + pollCountRef.current * 3000, 20000);
        console.log(`Analysis still pending, polling again in ${delay / 1000}s...`);
        pollTimeoutRef.current = setTimeout(() => {
          void fetchGuidance(componentId);
        }, delay);
        return;
      }
      setGuidance(data);
      setIsLoading(false);
    } catch (err) {
      if (requestId !== activeRequestRef.current) {
        return;
      }
      console.error('Error fetching deployment guidance:', err);
      setError(err instanceof Error ? err.message : 'Failed to fetch guidance');
      setGuidance(null);
      setIsLoading(false);
    }
  }, [appId, clearPendingPoll]);

  useEffect(() => {
    pollCountRef.current = 0;
    void fetchGuidance(selectedComponent);
    return () => {
      activeRequestRef.current += 1;
      clearPendingPoll();
    };
  }, [appId, selectedComponent, fetchGuidance, clearPendingPoll]);

  return {
    guidance,
    isLoading,
    error,
    analysisStatus,
    refetch: fetchGuidance,
  };
}
