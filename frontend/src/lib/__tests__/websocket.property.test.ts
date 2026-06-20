/**
 * Property Test: WebSocket Reconnection with Exponential Backoff
 * Feature: devops-ai-agent-frontend, Property 4: WebSocket Reconnection with Exponential Backoff
 * Validates: Requirements 5.8, 8.3
 *
 * This property test verifies that the WebSocket reconnection logic
 * implements exponential backoff correctly with delays: 1s, 2s, 4s, 8s, 16s
 */

import { describe, it, expect } from 'vitest';
import * as fc from 'fast-check';
import { calculateBackoffDelay } from '../websocket';

// Default configuration values
const DEFAULT_BASE_DELAY = 1000; // 1 second
const DEFAULT_MAX_DELAY = 16000; // 16 seconds
const MAX_RECONNECT_ATTEMPTS = 5;

describe('Property 4: WebSocket Reconnection with Exponential Backoff', () => {
  /**
   * Property: For any reconnection attempt, the delay should be at least
   * double the previous delay (exponential growth).
   */
  it('should have exponentially increasing delays between consecutive attempts', () => {
    fc.assert(
      fc.property(
        fc.integer({ min: 0, max: MAX_RECONNECT_ATTEMPTS - 2 }),
        (attempt: number) => {
          const currentDelay = calculateBackoffDelay(attempt, DEFAULT_BASE_DELAY, DEFAULT_MAX_DELAY);
          const nextDelay = calculateBackoffDelay(attempt + 1, DEFAULT_BASE_DELAY, DEFAULT_MAX_DELAY);

          // Next delay should be at least double the current delay
          // (unless capped by maxDelay)
          if (currentDelay < DEFAULT_MAX_DELAY) {
            expect(nextDelay).toBeGreaterThanOrEqual(currentDelay * 2);
          }
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: For any attempt number, the delay should follow the formula
   * baseDelay * 2^attempt, capped at maxDelay.
   */
  it('should calculate delay as baseDelay * 2^attempt, capped at maxDelay', () => {
    fc.assert(
      fc.property(
        fc.integer({ min: 0, max: 10 }),
        fc.integer({ min: 100, max: 5000 }),
        fc.integer({ min: 5000, max: 60000 }),
        (attempt: number, baseDelay: number, maxDelay: number) => {
          const delay = calculateBackoffDelay(attempt, baseDelay, maxDelay);
          const expectedDelay = Math.min(baseDelay * Math.pow(2, attempt), maxDelay);

          expect(delay).toBe(expectedDelay);
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: The delay should never exceed the maximum delay value.
   */
  it('should never exceed the maximum delay', () => {
    fc.assert(
      fc.property(
        fc.integer({ min: 0, max: 100 }),
        fc.integer({ min: 100, max: 5000 }),
        fc.integer({ min: 5000, max: 60000 }),
        (attempt: number, baseDelay: number, maxDelay: number) => {
          const delay = calculateBackoffDelay(attempt, baseDelay, maxDelay);

          expect(delay).toBeLessThanOrEqual(maxDelay);
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: The delay should always be at least the base delay.
   */
  it('should always be at least the base delay', () => {
    fc.assert(
      fc.property(
        fc.integer({ min: 0, max: 100 }),
        fc.integer({ min: 100, max: 5000 }),
        fc.integer({ min: 5000, max: 60000 }),
        (attempt: number, baseDelay: number, maxDelay: number) => {
          const delay = calculateBackoffDelay(attempt, baseDelay, maxDelay);

          expect(delay).toBeGreaterThanOrEqual(baseDelay);
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: For the default configuration, the delays should be
   * exactly 1s, 2s, 4s, 8s, 16s for attempts 0-4.
   */
  it('should produce expected delays for default configuration (1s, 2s, 4s, 8s, 16s)', () => {
    const expectedDelays = [1000, 2000, 4000, 8000, 16000];

    fc.assert(
      fc.property(
        fc.integer({ min: 0, max: 4 }),
        (attempt: number) => {
          const delay = calculateBackoffDelay(attempt, DEFAULT_BASE_DELAY, DEFAULT_MAX_DELAY);

          expect(delay).toBe(expectedDelays[attempt]);
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: The delay function should be deterministic - same inputs
   * should always produce the same output.
   */
  it('should be deterministic for the same inputs', () => {
    fc.assert(
      fc.property(
        fc.integer({ min: 0, max: 100 }),
        fc.integer({ min: 100, max: 5000 }),
        fc.integer({ min: 5000, max: 60000 }),
        (attempt: number, baseDelay: number, maxDelay: number) => {
          const delay1 = calculateBackoffDelay(attempt, baseDelay, maxDelay);
          const delay2 = calculateBackoffDelay(attempt, baseDelay, maxDelay);

          expect(delay1).toBe(delay2);
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: The delay should be a positive number for any valid input.
   */
  it('should always return a positive delay', () => {
    fc.assert(
      fc.property(
        fc.integer({ min: 0, max: 100 }),
        fc.integer({ min: 1, max: 5000 }),
        fc.integer({ min: 1, max: 60000 }),
        (attempt: number, baseDelay: number, maxDelay: number) => {
          const delay = calculateBackoffDelay(attempt, baseDelay, maxDelay);

          expect(delay).toBeGreaterThan(0);
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: For attempts beyond the cap point, the delay should
   * remain constant at maxDelay.
   */
  it('should remain constant at maxDelay for high attempt numbers', () => {
    fc.assert(
      fc.property(
        fc.integer({ min: 10, max: 100 }),
        (attempt: number) => {
          const delay = calculateBackoffDelay(attempt, DEFAULT_BASE_DELAY, DEFAULT_MAX_DELAY);

          // For high attempt numbers, delay should be capped at maxDelay
          expect(delay).toBe(DEFAULT_MAX_DELAY);
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: The sequence of delays should be monotonically non-decreasing.
   */
  it('should produce monotonically non-decreasing delays', () => {
    fc.assert(
      fc.property(
        fc.integer({ min: 0, max: 99 }),
        fc.integer({ min: 100, max: 5000 }),
        fc.integer({ min: 5000, max: 60000 }),
        (attempt: number, baseDelay: number, maxDelay: number) => {
          const currentDelay = calculateBackoffDelay(attempt, baseDelay, maxDelay);
          const nextDelay = calculateBackoffDelay(attempt + 1, baseDelay, maxDelay);

          // Next delay should be >= current delay
          expect(nextDelay).toBeGreaterThanOrEqual(currentDelay);
        }
      ),
      { numRuns: 100 }
    );
  });
});
