/**
 * API Configuration
 * Centralized API URL configuration for the frontend
 */

// Get API URL from environment or use default
const getApiUrl = (): string => {
  // In browser, use NEXT_PUBLIC_API_URL
  if (typeof window !== 'undefined') {
    return process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';
  }
  
  // On server, use API_URL or NEXT_PUBLIC_API_URL
  return process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';
};

// Get WebSocket URL from environment or use default
const getWsUrl = (): string => {
  if (typeof window !== 'undefined') {
    return process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000';
  }
  
  return process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000';
};

export const API_URL = getApiUrl();
export const WS_URL = getWsUrl();

// Helper function to build API endpoint URLs
export const buildApiUrl = (path: string): string => {
  // Remove leading slash if present
  const cleanPath = path.startsWith('/') ? path.slice(1) : path;
  
  // Remove /api prefix if present (since API_URL already includes it)
  const finalPath = cleanPath.startsWith('api/') ? cleanPath.slice(4) : cleanPath;
  
  return `${API_URL}/${finalPath}`;
};

// Helper function to build WebSocket URLs
export const buildWsUrl = (path: string): string => {
  const cleanPath = path.startsWith('/') ? path.slice(1) : path;
  return `${WS_URL}/${cleanPath}`;
};
