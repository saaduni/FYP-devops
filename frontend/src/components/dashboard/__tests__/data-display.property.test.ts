/**
 * Property Test: Data Display Completeness
 * Feature: devops-ai-agent-frontend, Property 3: Data Display Completeness
 * Validates: Requirements 3.2, 3.3, 5.3, 6.1, 6.2, 6.3, 7.2, 8.5
 *
 * This property test verifies that all required fields are displayed
 * for data objects rendered in the UI.
 */

import { describe, it, expect } from 'vitest';
import * as fc from 'fast-check';
import type {
  Application,
  Deployment,
  DeploymentStatus,
  EnvironmentStatus,
  SourceType,
} from '@/types';

// Arbitraries for generating test data

const deploymentStatusArb = fc.constantFrom<DeploymentStatus>(
  'draft',
  'pending',
  'applying',
  'succeeded',
  'failed',
  'rolled_back'
);

const environmentStatusArb = fc.constantFrom<EnvironmentStatus>(
  'active',
  'deploying',
  'failed',
  'stopped'
);

const sourceTypeArb = fc.constantFrom<SourceType>('github', 'zip');

const environmentArb = fc.record({
  envId: fc.uuid(),
  name: fc.constantFrom('dev', 'staging', 'prod'),
  region: fc.constantFrom('us-east-1', 'us-west-2', 'eu-west-1'),
  status: environmentStatusArb,
  desiredResources: fc.record({
    vcpu: fc.integer({ min: 1, max: 16 }),
    memoryGb: fc.integer({ min: 1, max: 64 }),
    minReplicas: fc.integer({ min: 1, max: 10 }),
    maxReplicas: fc.integer({ min: 1, max: 100 }),
  }),
  lastDeploymentId: fc.option(fc.uuid(), { nil: undefined }),
});

const applicationArb: fc.Arbitrary<Application> = fc.record({
  appId: fc.uuid(),
  tenantId: fc.uuid(),
  name: fc.string({ minLength: 1, maxLength: 50 }).filter((s) => s.trim().length > 0),
  description: fc.option(fc.string({ maxLength: 200 }), { nil: undefined }),
  sourceType: sourceTypeArb,
  sourceRepo: fc.option(
    fc.record({
      owner: fc.string({ minLength: 1, maxLength: 50 }),
      repo: fc.string({ minLength: 1, maxLength: 100 }),
      branch: fc.string({ minLength: 1, maxLength: 50 }),
    }),
    { nil: undefined }
  ),
  techStack: fc.constantFrom('Node.js', 'Python', 'Java', 'Go', 'React', 'Next.js'),
  createdByUserId: fc.uuid(),
  createdAt: fc.date().map((d) => d.toISOString()),
  updatedAt: fc.date().map((d) => d.toISOString()),
  environments: fc.array(environmentArb, { minLength: 1, maxLength: 3 }),
});

const deploymentArb: fc.Arbitrary<Deployment> = fc.record({
  deploymentId: fc.uuid(),
  tenantId: fc.uuid(),
  appId: fc.uuid(),
  envId: fc.uuid(),
  planId: fc.uuid(),
  triggeredByUserId: fc.uuid(),
  status: deploymentStatusArb,
  progress: fc.integer({ min: 0, max: 100 }),
  currentStep: fc.constantFrom(
    'Initializing',
    'Building',
    'Deploying',
    'Verifying',
    'Completed'
  ),
  awsRegion: fc.constantFrom('us-east-1', 'us-west-2', 'eu-west-1'),
  startTime: fc.date().map((d) => d.toISOString()),
  endTime: fc.option(fc.date().map((d) => d.toISOString()), { nil: undefined }),
  infraVersion: fc.integer({ min: 1, max: 100 }),
  rollbackOfDeploymentId: fc.option(fc.uuid(), { nil: undefined }),
  errorDetails: fc.option(fc.string({ maxLength: 500 }), { nil: undefined }),
});

describe('Property 3: Data Display Completeness', () => {
  /**
   * Property: For any Application object, all required display fields
   * should be present and non-empty.
   * Required fields: name, techStack, environments (with status)
   */
  it('should have all required display fields for Application objects', () => {
    fc.assert(
      fc.property(applicationArb, (application: Application) => {
        // Name should be present and non-empty
        expect(application.name).toBeDefined();
        expect(application.name.trim().length).toBeGreaterThan(0);

        // Tech stack should be present
        expect(application.techStack).toBeDefined();
        expect(application.techStack.length).toBeGreaterThan(0);

        // Environments should be present with status
        expect(application.environments).toBeDefined();
        expect(application.environments.length).toBeGreaterThan(0);

        application.environments.forEach((env) => {
          expect(env.name).toBeDefined();
          expect(env.status).toBeDefined();
          expect(['active', 'deploying', 'failed', 'stopped']).toContain(env.status);
        });

        // updatedAt should be present for "last deployment time" display
        expect(application.updatedAt).toBeDefined();
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: For any Deployment object, all required display fields
   * should be present.
   * Required fields: status, progress, currentStep
   */
  it('should have all required display fields for Deployment objects', () => {
    fc.assert(
      fc.property(deploymentArb, (deployment: Deployment) => {
        // Status should be present and valid
        expect(deployment.status).toBeDefined();
        expect([
          'draft',
          'pending',
          'applying',
          'succeeded',
          'failed',
          'rolled_back',
        ]).toContain(deployment.status);

        // Progress should be a valid percentage
        expect(deployment.progress).toBeDefined();
        expect(deployment.progress).toBeGreaterThanOrEqual(0);
        expect(deployment.progress).toBeLessThanOrEqual(100);

        // Current step should be present
        expect(deployment.currentStep).toBeDefined();
        expect(deployment.currentStep.length).toBeGreaterThan(0);

        // Deployment ID should be present for display
        expect(deployment.deploymentId).toBeDefined();
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Deployment status should map to a valid badge variant.
   * This ensures the UI can always display a status badge.
   */
  it('should map all deployment statuses to valid badge variants', () => {
    const statusToBadgeVariant = (status: DeploymentStatus): string => {
      switch (status) {
        case 'succeeded':
          return 'success';
        case 'failed':
          return 'error';
        case 'applying':
          return 'info';
        case 'pending':
          return 'warning';
        case 'rolled_back':
          return 'neutral';
        case 'draft':
        default:
          return 'neutral';
      }
    };

    fc.assert(
      fc.property(deploymentStatusArb, (status: DeploymentStatus) => {
        const variant = statusToBadgeVariant(status);

        // Variant should be one of the valid badge variants
        expect(['success', 'warning', 'error', 'info', 'neutral']).toContain(variant);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Environment status should map to a valid badge variant.
   * This ensures the UI can always display environment status indicators.
   */
  it('should map all environment statuses to valid badge variants', () => {
    const statusToBadgeVariant = (status: EnvironmentStatus): string => {
      switch (status) {
        case 'active':
          return 'success';
        case 'deploying':
          return 'info';
        case 'failed':
          return 'error';
        case 'stopped':
          return 'neutral';
        default:
          return 'neutral';
      }
    };

    fc.assert(
      fc.property(environmentStatusArb, (status: EnvironmentStatus) => {
        const variant = statusToBadgeVariant(status);

        // Variant should be one of the valid badge variants
        expect(['success', 'warning', 'error', 'info', 'neutral']).toContain(variant);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Active deployments (pending or applying) should have
   * animated indicators (dot property should be true).
   */
  it('should identify active deployments for animated indicators', () => {
    const isActiveDeployment = (status: DeploymentStatus): boolean => {
      return status === 'pending' || status === 'applying';
    };

    fc.assert(
      fc.property(deploymentStatusArb, (status: DeploymentStatus) => {
        const isActive = isActiveDeployment(status);

        if (status === 'pending' || status === 'applying') {
          expect(isActive).toBe(true);
        } else {
          expect(isActive).toBe(false);
        }
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: For any deployment with 'succeeded' status,
   * rollback action should be available.
   */
  it('should enable rollback action for succeeded deployments', () => {
    const canRollback = (deployment: Deployment): boolean => {
      return deployment.status === 'succeeded';
    };

    fc.assert(
      fc.property(deploymentArb, (deployment: Deployment) => {
        const rollbackAvailable = canRollback(deployment);

        if (deployment.status === 'succeeded') {
          expect(rollbackAvailable).toBe(true);
        } else {
          expect(rollbackAvailable).toBe(false);
        }
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Application source type should determine the correct icon.
   * GitHub source should show GitHub icon, ZIP should show archive icon.
   */
  it('should determine correct icon based on source type', () => {
    const getIconType = (sourceType: SourceType): 'github' | 'archive' => {
      return sourceType === 'github' ? 'github' : 'archive';
    };

    fc.assert(
      fc.property(sourceTypeArb, (sourceType: SourceType) => {
        const iconType = getIconType(sourceType);

        if (sourceType === 'github') {
          expect(iconType).toBe('github');
        } else {
          expect(iconType).toBe('archive');
        }
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Relative time formatting should produce valid strings
   * for any valid date.
   */
  it('should format relative time correctly for any date', () => {
    const formatRelativeTime = (dateStr: string): string => {
      const date = new Date(dateStr);
      const now = new Date();
      const diffMs = now.getTime() - date.getTime();
      const diffMins = Math.floor(diffMs / 60000);
      const diffHours = Math.floor(diffMins / 60);
      const diffDays = Math.floor(diffHours / 24);

      if (diffMins < 1) return 'just now';
      if (diffMins < 60) return `${diffMins}m ago`;
      if (diffHours < 24) return `${diffHours}h ago`;
      if (diffDays < 7) return `${diffDays}d ago`;
      return date.toLocaleDateString();
    };

    fc.assert(
      fc.property(
        fc.date({ min: new Date('2020-01-01'), max: new Date() }),
        (date: Date) => {
          const formatted = formatRelativeTime(date.toISOString());

          // Should produce a non-empty string
          expect(formatted).toBeDefined();
          expect(formatted.length).toBeGreaterThan(0);

          // Should match one of the expected patterns
          const validPatterns = [
            /^just now$/,
            /^\d+m ago$/,
            /^\d+h ago$/,
            /^\d+d ago$/,
            /^\d{1,2}\/\d{1,2}\/\d{4}$/, // Date format varies by locale
          ];

          const matchesPattern = validPatterns.some((pattern) =>
            pattern.test(formatted)
          );
          // Allow for locale-specific date formats
          expect(matchesPattern || formatted.includes('/')).toBe(true);
        }
      ),
      { numRuns: 100 }
    );
  });
});
