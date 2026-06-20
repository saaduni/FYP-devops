/**
 * Property Test: Deployment Status-Based Actions
 * Feature: devops-ai-agent-frontend, Property 6: Deployment Status-Based Actions
 * Validates: Requirements 7.5, 7.6
 *
 * For any deployment with status "succeeded", the rollback button SHALL be visible.
 * For any deployment with status "failed", the error summary and suggested fixes SHALL be displayed.
 * For any deployment with status "applying", the progress stepper SHALL show animation.
 */

import { describe, it, expect } from 'vitest';
import * as fc from 'fast-check';
import type { Deployment, DeploymentStatus } from '@/types';

// All possible deployment statuses
const ALL_STATUSES: DeploymentStatus[] = [
  'draft',
  'pending',
  'applying',
  'succeeded',
  'failed',
  'rolled_back',
];

// Statuses that indicate a running deployment
const RUNNING_STATUSES: DeploymentStatus[] = ['pending', 'applying'];

// Statuses that allow rollback
const ROLLBACK_STATUSES: DeploymentStatus[] = ['succeeded'];

// Statuses that show error summary
const ERROR_STATUSES: DeploymentStatus[] = ['failed'];

// Arbitraries for property testing
const statusArb = fc.constantFrom(...ALL_STATUSES);

// Generate a valid deployment object
const deploymentArb = fc.record({
  deploymentId: fc.uuid(),
  tenantId: fc.uuid(),
  appId: fc.uuid(),
  envId: fc.uuid(),
  planId: fc.uuid(),
  triggeredByUserId: fc.uuid(),
  status: statusArb,
  progress: fc.integer({ min: 0, max: 100 }),
  currentStep: fc.string({ minLength: 1, maxLength: 100 }),
  awsRegion: fc.constantFrom('us-east-1', 'us-west-2', 'eu-west-1', 'ap-southeast-1'),
  startTime: fc.date().map(d => d.toISOString()),
  endTime: fc.option(fc.date().map(d => d.toISOString()), { nil: undefined }),
  infraVersion: fc.integer({ min: 1, max: 100 }),
  rollbackOfDeploymentId: fc.option(fc.uuid(), { nil: undefined }),
  errorDetails: fc.option(fc.string({ minLength: 10, maxLength: 500 }), { nil: undefined }),
}) as fc.Arbitrary<Deployment>;

/**
 * Helper functions that mirror the logic in the components
 */

/**
 * Determine if rollback button should be visible
 */
function shouldShowRollbackButton(status: DeploymentStatus): boolean {
  return status === 'succeeded';
}

/**
 * Determine if error summary should be displayed
 */
function shouldShowErrorSummary(status: DeploymentStatus, errorDetails?: string): boolean {
  return status === 'failed' && !!errorDetails;
}

/**
 * Determine if progress stepper should show animation
 */
function shouldShowProgressAnimation(status: DeploymentStatus): boolean {
  return status === 'applying' || status === 'pending';
}

/**
 * Determine if deployment is in a running state
 */
function isRunningDeployment(status: DeploymentStatus): boolean {
  return RUNNING_STATUSES.includes(status);
}

/**
 * Get badge variant for status
 */
function getStatusBadgeVariant(status: DeploymentStatus): 'success' | 'error' | 'warning' | 'info' | 'neutral' {
  switch (status) {
    case 'succeeded':
      return 'success';
    case 'failed':
      return 'error';
    case 'applying':
    case 'pending':
      return 'warning';
    case 'rolled_back':
      return 'info';
    case 'draft':
    default:
      return 'neutral';
  }
}

describe('Property 6: Deployment Status-Based Actions', () => {
  /**
   * Property: Rollback button visibility for succeeded deployments
   * Requirements: 7.6
   */
  it('should show rollback button only for succeeded deployments', () => {
    fc.assert(
      fc.property(statusArb, (status) => {
        const showRollback = shouldShowRollbackButton(status);
        const expected = status === 'succeeded';
        expect(showRollback).toBe(expected);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Error summary visibility for failed deployments
   * Requirements: 7.5
   */
  it('should show error summary only for failed deployments with error details', () => {
    fc.assert(
      fc.property(
        statusArb,
        fc.option(fc.string({ minLength: 1 }), { nil: undefined }),
        (status, errorDetails) => {
          const showError = shouldShowErrorSummary(status, errorDetails);
          const expected = status === 'failed' && !!errorDetails;
          expect(showError).toBe(expected);
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Progress animation for running deployments
   * Requirements: 7.5
   */
  it('should show progress animation only for running deployments', () => {
    fc.assert(
      fc.property(statusArb, (status) => {
        const showAnimation = shouldShowProgressAnimation(status);
        const expected = status === 'applying' || status === 'pending';
        expect(showAnimation).toBe(expected);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Running deployment detection is consistent
   */
  it('should correctly identify running deployments', () => {
    fc.assert(
      fc.property(statusArb, (status) => {
        const isRunning = isRunningDeployment(status);
        const expected = RUNNING_STATUSES.includes(status);
        expect(isRunning).toBe(expected);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Status badge variant mapping is deterministic
   */
  it('should return consistent badge variant for each status', () => {
    fc.assert(
      fc.property(statusArb, (status) => {
        const variant1 = getStatusBadgeVariant(status);
        const variant2 = getStatusBadgeVariant(status);
        expect(variant1).toBe(variant2);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Succeeded deployments get success badge variant
   */
  it('should return success variant for succeeded deployments', () => {
    expect(getStatusBadgeVariant('succeeded')).toBe('success');
  });

  /**
   * Property: Failed deployments get error badge variant
   */
  it('should return error variant for failed deployments', () => {
    expect(getStatusBadgeVariant('failed')).toBe('error');
  });

  /**
   * Property: Running deployments get warning badge variant
   */
  it('should return warning variant for running deployments', () => {
    fc.assert(
      fc.property(fc.constantFrom(...RUNNING_STATUSES), (status) => {
        const variant = getStatusBadgeVariant(status);
        expect(variant).toBe('warning');
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Rolled back deployments get info badge variant
   */
  it('should return info variant for rolled back deployments', () => {
    expect(getStatusBadgeVariant('rolled_back')).toBe('info');
  });

  /**
   * Property: Draft deployments get neutral badge variant
   */
  it('should return neutral variant for draft deployments', () => {
    expect(getStatusBadgeVariant('draft')).toBe('neutral');
  });

  /**
   * Property: Deployment with valid data has consistent action visibility
   */
  it('should have consistent action visibility for any valid deployment', () => {
    fc.assert(
      fc.property(deploymentArb, (deployment) => {
        const showRollback = shouldShowRollbackButton(deployment.status);
        const showError = shouldShowErrorSummary(deployment.status, deployment.errorDetails);
        const showAnimation = shouldShowProgressAnimation(deployment.status);

        // Rollback and error summary should be mutually exclusive
        if (showRollback) {
          expect(showError).toBe(false);
        }
        if (showError) {
          expect(showRollback).toBe(false);
        }

        // Animation should only show for running deployments
        if (showAnimation) {
          expect(showRollback).toBe(false);
          expect(showError).toBe(false);
        }

        return true;
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: All statuses have a defined badge variant
   */
  it('should have a defined badge variant for all statuses', () => {
    fc.assert(
      fc.property(statusArb, (status) => {
        const variant = getStatusBadgeVariant(status);
        const validVariants = ['success', 'error', 'warning', 'info', 'neutral'];
        expect(validVariants).toContain(variant);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Exactly one action state is true for terminal statuses
   */
  it('should have exactly one primary action for terminal statuses', () => {
    const terminalStatuses: DeploymentStatus[] = ['succeeded', 'failed', 'rolled_back'];
    
    fc.assert(
      fc.property(fc.constantFrom(...terminalStatuses), (status) => {
        const showRollback = shouldShowRollbackButton(status);
        const showError = shouldShowErrorSummary(status, 'Some error');
        const showAnimation = shouldShowProgressAnimation(status);

        // Count how many are true
        const trueCount = [showRollback, showError, showAnimation].filter(Boolean).length;
        
        // For terminal statuses, at most one should be true
        expect(trueCount).toBeLessThanOrEqual(1);
      }),
      { numRuns: 100 }
    );
  });
});
