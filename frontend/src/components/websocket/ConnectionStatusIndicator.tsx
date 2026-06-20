'use client';

/**
 * ConnectionStatusIndicator - WebSocket connection status display component
 * 
 * Features:
 * - Visual connection status indicator
 * - Reconnection attempt counter
 * - Manual reconnect button
 * - Tooltip with connection details
 */

import React from 'react';
import { ConnectionState } from '@/hooks/useWebSocket';

interface ConnectionStatusIndicatorProps {
  connectionState: ConnectionState;
  reconnectAttempts?: number;
  onReconnect?: () => void;
}

export function ConnectionStatusIndicator({
  connectionState,
  reconnectAttempts = 0,
  onReconnect,
}: ConnectionStatusIndicatorProps) {
  // Get status color and icon
  const getStatusDisplay = (state: ConnectionState) => {
    switch (state) {
      case 'connected':
        return {
          color: 'bg-green-500',
          text: 'Connected',
          textColor: 'text-green-700',
          icon: (
            <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
              <path
                fillRule="evenodd"
                d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z"
                clipRule="evenodd"
              />
            </svg>
          ),
        };
      
      case 'connecting':
        return {
          color: 'bg-yellow-500 animate-pulse',
          text: 'Connecting...',
          textColor: 'text-yellow-700',
          icon: (
            <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
              <circle
                className="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                strokeWidth="4"
              />
              <path
                className="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
              />
            </svg>
          ),
        };
      
      case 'disconnected':
        return {
          color: 'bg-gray-400',
          text: 'Disconnected',
          textColor: 'text-gray-700',
          icon: (
            <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
              <path
                fillRule="evenodd"
                d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z"
                clipRule="evenodd"
              />
            </svg>
          ),
        };
      
      case 'error':
        return {
          color: 'bg-red-500',
          text: 'Connection Error',
          textColor: 'text-red-700',
          icon: (
            <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
              <path
                fillRule="evenodd"
                d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7 4a1 1 0 11-2 0 1 1 0 012 0zm-1-9a1 1 0 00-1 1v4a1 1 0 102 0V6a1 1 0 00-1-1z"
                clipRule="evenodd"
              />
            </svg>
          ),
        };
      
      default:
        return {
          color: 'bg-gray-400',
          text: 'Unknown',
          textColor: 'text-gray-700',
          icon: null,
        };
    }
  };

  const statusDisplay = getStatusDisplay(connectionState);

  return (
    <div className="flex items-center space-x-2">
      {/* Status Indicator */}
      <div className="flex items-center space-x-2">
        <div className={`w-2 h-2 rounded-full ${statusDisplay.color}`} />
        <span className={`text-xs font-medium ${statusDisplay.textColor}`}>
          {statusDisplay.text}
        </span>
        {statusDisplay.icon && (
          <span className={statusDisplay.textColor}>
            {statusDisplay.icon}
          </span>
        )}
      </div>

      {/* Reconnection Attempts */}
      {reconnectAttempts > 0 && connectionState !== 'connected' && (
        <span className="text-xs text-gray-500">
          (Attempt {reconnectAttempts}/5)
        </span>
      )}

      {/* Manual Reconnect Button */}
      {(connectionState === 'disconnected' || connectionState === 'error') && onReconnect && (
        <button
          onClick={onReconnect}
          className="text-xs px-2 py-1 bg-blue-500 text-white rounded hover:bg-blue-600 transition-colors focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-1"
          title="Reconnect manually"
        >
          Reconnect
        </button>
      )}
    </div>
  );
}
