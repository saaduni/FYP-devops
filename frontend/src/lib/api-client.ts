/**
 * API Client utilities for making authenticated requests
 * Requirements: 1.6 - JWT tokens included in all authenticated API requests
 */

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

export interface RequestConfig {
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE' | 'PATCH';
  body?: unknown;
  headers?: Record<string, string>;
  token?: string;
}

export interface PreparedRequest {
  url: string;
  init: RequestInit;
  hasAuthHeader: boolean;
  authHeaderValue?: string;
}

/**
 * Prepare a request with proper headers
 * If token is provided, includes Authorization header
 * If token is not provided, no Authorization header is included
 */
export function prepareRequest(
  endpoint: string,
  config: RequestConfig = {}
): PreparedRequest {
  const { method = 'GET', body, headers = {}, token } = config;

  const requestHeaders: Record<string, string> = {
    'Content-Type': 'application/json',
    ...headers,
  };

  // Only include Authorization header if token is provided
  if (token) {
    requestHeaders['Authorization'] = `Bearer ${token}`;
  }

  const init: RequestInit = {
    method,
    headers: requestHeaders,
    credentials: 'include',
  };

  if (body && method !== 'GET') {
    init.body = JSON.stringify(body);
  }

  const url = endpoint.startsWith('http') ? endpoint : `${API_URL}${endpoint}`;

  return {
    url,
    init,
    hasAuthHeader: !!token,
    authHeaderValue: token ? `Bearer ${token}` : undefined,
  };
}

/**
 * Check if a request has a valid auth header
 */
export function hasValidAuthHeader(request: PreparedRequest): boolean {
  return request.hasAuthHeader && !!request.authHeaderValue;
}

/**
 * Check if a request has no auth header (for unauthenticated requests)
 */
export function hasNoAuthHeader(request: PreparedRequest): boolean {
  return !request.hasAuthHeader && !request.authHeaderValue;
}

/**
 * Extract the token from an auth header value
 */
export function extractTokenFromHeader(headerValue: string): string | null {
  if (!headerValue) return null;
  
  const match = headerValue.match(/^Bearer\s+(.+)$/);
  return match ? match[1] : null;
}

/**
 * Validate that a token is in the correct format
 * JWT tokens have 3 parts separated by dots
 */
export function isValidTokenFormat(token: string): boolean {
  if (!token || typeof token !== 'string') return false;
  
  // JWT tokens have 3 base64-encoded parts separated by dots
  const parts = token.split('.');
  if (parts.length !== 3) return false;
  
  // Each part should be non-empty
  return parts.every(part => part.length > 0);
}

/**
 * Create an authenticated request
 * Throws if no token is provided
 */
export function createAuthenticatedRequest(
  endpoint: string,
  token: string,
  config: Omit<RequestConfig, 'token'> = {}
): PreparedRequest {
  if (!token) {
    throw new Error('Token is required for authenticated requests');
  }
  
  return prepareRequest(endpoint, { ...config, token });
}

/**
 * Create an unauthenticated request
 * Ensures no token is included
 */
export function createUnauthenticatedRequest(
  endpoint: string,
  config: Omit<RequestConfig, 'token'> = {}
): PreparedRequest {
  return prepareRequest(endpoint, { ...config, token: undefined });
}

/**
 * List of endpoints that require authentication
 */
export const AUTHENTICATED_ENDPOINTS = [
  '/applications',
  '/deployments',
  '/plans',
  '/chat',
  '/monitoring',
  '/settings',
  '/admin',
  '/auth/me',
  '/auth/logout',
];

/**
 * List of endpoints that do NOT require authentication
 */
export const UNAUTHENTICATED_ENDPOINTS = [
  '/auth/login',
  '/auth/register',
  '/auth/github/authorize',
  '/auth/github/callback',
  '/auth/forgot-password',
  '/auth/reset-password',
];

/**
 * Check if an endpoint requires authentication
 */
export function requiresAuthentication(endpoint: string): boolean {
  // Check if it matches any authenticated endpoint pattern
  return AUTHENTICATED_ENDPOINTS.some(authEndpoint => 
    endpoint.startsWith(authEndpoint)
  );
}

/**
 * Check if an endpoint is public (no auth required)
 */
export function isPublicEndpoint(endpoint: string): boolean {
  return UNAUTHENTICATED_ENDPOINTS.some(publicEndpoint => 
    endpoint.startsWith(publicEndpoint)
  );
}
