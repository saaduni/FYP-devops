'use client';

/**
 * DeploymentStatusCard - Real-time deployment status display component
 * 
 * Features:
 * - Real-time status updates via WebSocket
 * - Progress bar visualization
 * - Current step display
 * - Connection status indicator
 * - Error handling and display
 */

import React, { useState, useCallback } from 'react';
import { useWebSocket, DeploymentUpdate, ErrorMessage, CompletionMessage } from '@/hooks/useWebSocket';
import { ConnectionStatusIndicator } from '../websocket/ConnectionStatusIndicator';

interface DeploymentStatusCardProps {
  deploymentId: string;
  initialStatus?: string;
  initialProgress?: number;
  onComplete?: (success: boolean) => void;
}

export function DeploymentStatusCard({
  deploymentId,
  initialStatus = 'pending',
  initialProgress = 0,
  onComplete,
}: DeploymentStatusCardProps) {
  const [status, setStatus] = useState(initialStatus);
  const [progress, setProgress] = useState(initialProgress);
  const [currentStep, setCurrentStep] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [isComplete, setIsComplete] = useState(false);
  const [completionMessage, setCompletionMessage] = useState<string | null>(null);

  // Handle status updates
  const handleStatusUpdate = useCallback((update: DeploymentUpdate) => {
    setStatus(update.status);
    setProgress(update.progress);
    setCurrentStep(update.current_step);
    setError(null); // Clear any previous errors
  }, []);

  // Handle errors
  const handleError = useCallback((errorMsg: ErrorMessage) => {
    setError(errorMsg.error_message);
    setStatus('failed');
  }, []);

  // Handle completion
  const handleCompletion = useCallback((completion: CompletionMessage) => {
    setIsComplete(true);
    setCompletionMessage(completion.message);
    setProgress(100);
    setStatus(completion.success ? 'completed' : 'failed');
    
    if (onComplete) {
      onComplete(completion.success);
    }
  }, [onComplete]);

  // Use WebSocket hook
  const { connectionState, reconnect, reconnectAttempts } = useWebSocket({
    deploymentId,
    onStatusUpdate: handleStatusUpdate,
    onError: handleError,
    onCompletion: handleCompletion,
  });

  // Get status color
  const getStatusColor = (currentStatus: string): string => {
    switch (currentStatus) {
      case 'completed':
        return 'text-green-600 bg-green-50 border-green-200';
      case 'failed':
        return 'text-red-600 bg-red-50 border-red-200';
      case 'in_progress':
      case 'deploying':
        return 'text-blue-600 bg-blue-50 border-blue-200';
      case 'pending':
      case 'initializing':
        return 'text-yellow-600 bg-yellow-50 border-yellow-200';
      default:
        return 'text-gray-600 bg-gray-50 border-gray-200';
    }
  };

  // Get progress bar color
  const getProgressColor = (currentStatus: string): string => {
    switch (currentStatus) {
      case 'completed':
        return 'bg-green-500';
      case 'failed':
        return 'bg-red-500';
      case 'in_progress':
      case 'deploying':
        return 'bg-blue-500';
      default:
        return 'bg-gray-400';
    }
  };

  // Format status text
  const formatStatus = (currentStatus: string): string => {
    return currentStatus
      .split('_')
      .map(word => word.charAt(0).toUpperCase() + word.slice(1))
      .join(' ');
  };

  return (
    <div className="bg-white rounded-lg shadow-md border border-gray-200 p-6">
      {/* Header with connection status */}
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-lg font-semibold text-gray-900">
          Deployment Status
        </h3>
        <ConnectionStatusIndicator
          connectionState={connectionState}
          reconnectAttempts={reconnectAttempts}
          onReconnect={reconnect}
        />
      </div>

      {/* Deployment ID */}
      <div className="mb-4">
        <p className="text-sm text-gray-500">Deployment ID</p>
        <p className="text-sm font-mono text-gray-900 truncate">{deploymentId}</p>
      </div>

      {/* Status Badge */}
      <div className="mb-4">
        <span className={`inline-flex items-center px-3 py-1 rounded-full text-sm font-medium border ${getStatusColor(status)}`}>
          {formatStatus(status)}
        </span>
      </div>

      {/* Progress Bar */}
      <div className="mb-4">
        <div className="flex items-center justify-between mb-2">
          <span className="text-sm font-medium text-gray-700">Progress</span>
          <span className="text-sm font-medium text-gray-900">{progress}%</span>
        </div>
        <div className="w-full bg-gray-200 rounded-full h-3 overflow-hidden">
          <div
            className={`h-full transition-all duration-500 ease-out ${getProgressColor(status)}`}
            style={{ width: `${progress}%` }}
          />
        </div>
      </div>

      {/* Current Step */}
      {currentStep && (
        <div className="mb-4">
          <p className="text-sm text-gray-500 mb-1">Current Step</p>
          <p className="text-sm text-gray-900">{currentStep}</p>
        </div>
      )}

      {/* Error Message */}
      {error && (
        <div className="mb-4 p-4 bg-red-50 border border-red-200 rounded-md">
          <div className="flex items-start">
            <svg
              className="w-5 h-5 text-red-600 mt-0.5 mr-2 flex-shrink-0"
              fill="currentColor"
              viewBox="0 0 20 20"
            >
              <path
                fillRule="evenodd"
                d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z"
                clipRule="evenodd"
              />
            </svg>
            <div>
              <h4 className="text-sm font-medium text-red-800">Deployment Error</h4>
              <p className="text-sm text-red-700 mt-1">{error}</p>
            </div>
          </div>
        </div>
      )}

      {/* Completion Message */}
      {isComplete && completionMessage && (
        <div className={`p-4 rounded-md ${status === 'completed' ? 'bg-green-50 border border-green-200' : 'bg-red-50 border border-red-200'}`}>
          <div className="flex items-start">
            <svg
              className={`w-5 h-5 mt-0.5 mr-2 flex-shrink-0 ${status === 'completed' ? 'text-green-600' : 'text-red-600'}`}
              fill="currentColor"
              viewBox="0 0 20 20"
            >
              {status === 'completed' ? (
                <path
                  fillRule="evenodd"
                  d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z"
                  clipRule="evenodd"
                />
              ) : (
                <path
                  fillRule="evenodd"
                  d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z"
                  clipRule="evenodd"
                />
              )}
            </svg>
            <div>
              <h4 className={`text-sm font-medium ${status === 'completed' ? 'text-green-800' : 'text-red-800'}`}>
                {status === 'completed' ? 'Deployment Complete' : 'Deployment Failed'}
              </h4>
              <p className={`text-sm mt-1 ${status === 'completed' ? 'text-green-700' : 'text-red-700'}`}>
                {completionMessage}
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Disconnected State */}
      {connectionState === 'disconnected' && !isComplete && (
        <div className="mt-4 p-4 bg-yellow-50 border border-yellow-200 rounded-md">
          <div className="flex items-center">
            <svg
              className="w-5 h-5 text-yellow-600 mr-2"
              fill="currentColor"
              viewBox="0 0 20 20"
            >
              <path
                fillRule="evenodd"
                d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z"
                clipRule="evenodd"
              />
            </svg>
            <p className="text-sm text-yellow-800">
              Connection lost. Updates may be delayed.
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
