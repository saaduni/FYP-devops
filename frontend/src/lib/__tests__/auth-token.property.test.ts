/**
 * Property Test: Authentication Token Inclusion
 * Feature: devops-ai-agent-frontend, Property 2: Authentication Token Inclusion
 * Validates: Requirements 1.6
 *
 * For any authenticated API request made by the application, the request headers
 * SHALL include a valid JWT token, and for any request made before authentication,
 * no token SHALL be included.
 */

import { describe, it, expect } from 'vitest';
import * as fc from 'fast-check';
import {
  prepareRequest,
  createAuthenticatedRequest,
  createUnauthenticatedRequest,
  hasValidAuthHeader,
  hasNoAuthHeader,
  extractTokenFromHeader,
  isValidTokenFormat,
  requiresAuthentication,
  isPublicEndpoint,
  AUTHENTICATED_ENDPOINTS,
  UNAUTHENTICATED_ENDPOINTS,
} from '../api-client';

// Generator for valid JWT-like tokens (3 parts separated by dots)
const validTokenArb = fc.tuple(
  fc.base64String({ minLength: 10, maxLength: 50 }),
  fc.base64String({ minLength: 10, maxLength: 100 }),
  fc.base64String({ minLength: 10, maxLength: 50 })
).map(([header, payload, signature]) => 
  `${header.replace(/=/g, '')}.${payload.replace(/=/g, '')}.${signature.replace(/=/g, '')}`
);

// Generator for invalid tokens
const invalidTokenArb = fc.oneof(
  fc.constant(''),
  fc.constant('invalid'),
  fc.constant('only.two.parts.here.extra'),
  fc.string({ minLength: 1, maxLength: 20 }).filter(s => !s.includes('.')),
);

// Generator for API endpoints
const authenticatedEndpointArb = fc.constantFrom(...AUTHENTICATED_ENDPOINTS);
const unauthenticatedEndpointArb = fc.constantFrom(...UNAUTHENTICATED_ENDPOINTS);

describe('Property 2: Authentication Token Inclusion', () => {
  /**
   * Property: Authenticated requests SHALL include Authorization header with Bearer token
   */
  it('should include Authorization header with Bearer token for authenticated requests', () => {
    fc.assert(
      fc.property(
        authenticatedEndpointArb,
        validTokenArb,
        (endpoint, token) => {
          const request = createAuthenticatedRequest(endpoint, token);
          
          // Request should have auth header
          expect(request.hasAuthHeader).toBe(true);
          
          // Auth header should be in Bearer format
          expect(request.authHeaderValue).toBe(`Bearer ${token}`);
          
          // Should pass validation
          expect(hasValidAuthHeader(request)).toBe(true);
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Unauthenticated requests SHALL NOT include Authorization header
   */
  it('should not include Authorization header for unauthenticated requests', () => {
    fc.assert(
      fc.property(
        unauthenticatedEndpointArb,
        (endpoint) => {
          const request = createUnauthenticatedRequest(endpoint);
          
          // Request should not have auth header
          expect(request.hasAuthHeader).toBe(false);
          expect(request.authHeaderValue).toBeUndefined();
          
          // Should pass no-auth validation
          expect(hasNoAuthHeader(request)).toBe(true);
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Token extraction from header should return the original token
   */
  it('should correctly extract token from Authorization header', () => {
    fc.assert(
      fc.property(validTokenArb, (token) => {
        const headerValue = `Bearer ${token}`;
        const extracted = extractTokenFromHeader(headerValue);
        
        // Extracted token should match original
        expect(extracted).toBe(token);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Invalid header formats should not extract a token
   */
  it('should return null for invalid Authorization header formats', () => {
    const invalidHeaderArb = fc.oneof(
      fc.constant(''),
      fc.constant('Basic abc123'),
      fc.constant('Token abc123'),
      fc.string({ minLength: 1, maxLength: 50 }).filter(s => !s.startsWith('Bearer ')),
    );

    fc.assert(
      fc.property(invalidHeaderArb, (headerValue) => {
        const extracted = extractTokenFromHeader(headerValue);
        expect(extracted).toBeNull();
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Valid JWT tokens should pass format validation
   */
  it('should validate JWT token format correctly', () => {
    fc.assert(
      fc.property(validTokenArb, (token) => {
        expect(isValidTokenFormat(token)).toBe(true);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Invalid tokens should fail format validation
   */
  it('should reject invalid token formats', () => {
    fc.assert(
      fc.property(invalidTokenArb, (token) => {
        expect(isValidTokenFormat(token)).toBe(false);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Authenticated endpoints should require authentication
   */
  it('should correctly identify endpoints requiring authentication', () => {
    fc.assert(
      fc.property(authenticatedEndpointArb, (endpoint) => {
        expect(requiresAuthentication(endpoint)).toBe(true);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Public endpoints should not require authentication
   */
  it('should correctly identify public endpoints', () => {
    fc.assert(
      fc.property(unauthenticatedEndpointArb, (endpoint) => {
        expect(isPublicEndpoint(endpoint)).toBe(true);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: prepareRequest with token should always include auth header
   */
  it('should always include auth header when token is provided', () => {
    const endpointArb = fc.constantFrom(
      '/applications',
      '/deployments',
      '/chat/sessions',
      '/monitoring/metrics'
    );

    fc.assert(
      fc.property(endpointArb, validTokenArb, (endpoint, token) => {
        const request = prepareRequest(endpoint, { token });
        
        expect(request.hasAuthHeader).toBe(true);
        expect(request.authHeaderValue).toContain('Bearer');
        expect(request.authHeaderValue).toContain(token);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: prepareRequest without token should never include auth header
   */
  it('should never include auth header when token is not provided', () => {
    const endpointArb = fc.constantFrom(
      '/auth/login',
      '/auth/register',
      '/auth/github/authorize'
    );

    fc.assert(
      fc.property(endpointArb, (endpoint) => {
        const request = prepareRequest(endpoint, {});
        
        expect(request.hasAuthHeader).toBe(false);
        expect(request.authHeaderValue).toBeUndefined();
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Request URL should be properly constructed
   */
  it('should construct proper request URLs', () => {
    const relativeEndpointArb = fc.constantFrom(
      '/applications',
      '/deployments/123',
      '/chat/sessions/abc'
    );

    fc.assert(
      fc.property(relativeEndpointArb, (endpoint) => {
        const request = prepareRequest(endpoint);
        
        // URL should contain the endpoint
        expect(request.url).toContain(endpoint);
        
        // URL should be a valid URL format
        expect(() => new URL(request.url)).not.toThrow();
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: createAuthenticatedRequest should throw without token
   */
  it('should throw error when creating authenticated request without token', () => {
    fc.assert(
      fc.property(authenticatedEndpointArb, (endpoint) => {
        expect(() => createAuthenticatedRequest(endpoint, '')).toThrow();
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Request headers should always include Content-Type
   */
  it('should always include Content-Type header', () => {
    fc.assert(
      fc.property(
        fc.constantFrom(...AUTHENTICATED_ENDPOINTS, ...UNAUTHENTICATED_ENDPOINTS),
        fc.option(validTokenArb),
        (endpoint, maybeToken) => {
          const request = prepareRequest(endpoint, { 
            token: maybeToken ?? undefined 
          });
          
          const headers = request.init.headers as Record<string, string>;
          expect(headers['Content-Type']).toBe('application/json');
        }
      ),
      { numRuns: 100 }
    );
  });
});
