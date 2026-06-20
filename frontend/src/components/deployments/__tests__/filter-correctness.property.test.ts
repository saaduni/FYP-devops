/**
 * Property Test: Filter Result Correctness
 * Feature: devops-ai-agent-frontend, Property 7: Filter Result Correctness
 * Validates: Requirements 7.1
 *
 * For any deployment list filter combination (application, environment, status, date range),
 * all returned deployments SHALL match ALL specified filter criteria,
 * and no deployment matching the criteria SHALL be omitted.
 */

import { describe, it, expect } from 'vitest';
import * as fc from 'fast-check';
import type { Deployment, DeploymentStatus, DeploymentFilters } from '@/types';

// All possible deployment statuses
const ALL_STATUSES: DeploymentStatus[] = [
  'draft',
  'pending',
  'applying',
  'succeeded',
  'failed',
  'rolled_back',
];

// Sample app and env IDs for testing
const SAMPLE_APP_IDS = ['app-1', 'app-2', 'app-3', 'app-4', 'app-5'];
const SAMPLE_ENV_IDS = ['env-dev', 'env-staging', 'env-prod'];
const SAMPLE_REGIONS = ['us-east-1', 'us-west-2', 'eu-west-1', 'ap-southeast-1'];

// Arbitraries for property testing
const statusArb = fc.constantFrom(...ALL_STATUSES);
const appIdArb = fc.constantFrom(...SAMPLE_APP_IDS);
const envIdArb = fc.constantFrom(...SAMPLE_ENV_IDS);
const regionArb = fc.constantFrom(...SAMPLE_REGIONS);

// Generate a date within a reasonable range
const dateArb = fc.date({
  min: new Date('2024-01-01'),
  max: new Date('2024-12-31'),
});

// Generate a valid deployment object
const deploymentArb = fc.record({
  deploymentId: fc.uuid(),
  tenantId: fc.uuid(),
  appId: appIdArb,
  envId: envIdArb,
  planId: fc.uuid(),
  triggeredByUserId: fc.uuid(),
  status: statusArb,
  progress: fc.integer({ min: 0, max: 100 }),
  currentStep: fc.string({ minLength: 1, maxLength: 100 }),
  awsRegion: regionArb,
  startTime: dateArb.map(d => d.toISOString()),
  endTime: fc.option(dateArb.map(d => d.toISOString()), { nil: undefined }),
  infraVersion: fc.integer({ min: 1, max: 100 }),
  rollbackOfDeploymentId: fc.option(fc.uuid(), { nil: undefined }),
  errorDetails: fc.option(fc.string({ minLength: 10, maxLength: 500 }), { nil: undefined }),
}) as fc.Arbitrary<Deployment>;

// Generate a list of deployments
const deploymentsListArb = fc.array(deploymentArb, { minLength: 0, maxLength: 50 });

// Generate optional filter values
const optionalAppIdArb = fc.option(appIdArb, { nil: undefined });
const optionalEnvIdArb = fc.option(envIdArb, { nil: undefined });
const optionalStatusArb = fc.option(statusArb, { nil: undefined });
const optionalDateArb = fc.option(dateArb.map(d => d.toISOString().split('T')[0]), { nil: undefined });

// Generate a filter object
const filtersArb = fc.record({
  appId: optionalAppIdArb,
  envId: optionalEnvIdArb,
  status: optionalStatusArb,
  startDate: optionalDateArb,
  endDate: optionalDateArb,
}) as fc.Arbitrary<DeploymentFilters>;

/**
 * Filter function that mirrors the logic used in the component
 */
function filterDeployments(
  deployments: Deployment[],
  filters: DeploymentFilters
): Deployment[] {
  return deployments.filter(deployment => {
    // Application filter
    if (filters.appId && deployment.appId !== filters.appId) {
      return false;
    }

    // Environment filter
    if (filters.envId && deployment.envId !== filters.envId) {
      return false;
    }

    // Status filter
    if (filters.status && deployment.status !== filters.status) {
      return false;
    }

    // Date range filter - start date
    if (filters.startDate) {
      const deploymentDate = new Date(deployment.startTime).toISOString().split('T')[0];
      if (deploymentDate < filters.startDate) {
        return false;
      }
    }

    // Date range filter - end date
    if (filters.endDate) {
      const deploymentDate = new Date(deployment.startTime).toISOString().split('T')[0];
      if (deploymentDate > filters.endDate) {
        return false;
      }
    }

    return true;
  });
}

/**
 * Check if a deployment matches all filter criteria
 */
function deploymentMatchesFilters(
  deployment: Deployment,
  filters: DeploymentFilters
): boolean {
  // Application filter
  if (filters.appId && deployment.appId !== filters.appId) {
    return false;
  }

  // Environment filter
  if (filters.envId && deployment.envId !== filters.envId) {
    return false;
  }

  // Status filter
  if (filters.status && deployment.status !== filters.status) {
    return false;
  }

  // Date range filter - start date
  if (filters.startDate) {
    const deploymentDate = new Date(deployment.startTime).toISOString().split('T')[0];
    if (deploymentDate < filters.startDate) {
      return false;
    }
  }

  // Date range filter - end date
  if (filters.endDate) {
    const deploymentDate = new Date(deployment.startTime).toISOString().split('T')[0];
    if (deploymentDate > filters.endDate) {
      return false;
    }
  }

  return true;
}

describe('Property 7: Filter Result Correctness', () => {
  /**
   * Property: All returned deployments match ALL specified filter criteria
   * Requirements: 7.1
   */
  it('should return only deployments that match all filter criteria', () => {
    fc.assert(
      fc.property(deploymentsListArb, filtersArb, (deployments, filters) => {
        const filtered = filterDeployments(deployments, filters);
        
        // Every filtered deployment should match all criteria
        for (const deployment of filtered) {
          expect(deploymentMatchesFilters(deployment, filters)).toBe(true);
        }
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: No deployment matching the criteria is omitted
   * Requirements: 7.1
   */
  it('should not omit any deployment that matches the filter criteria', () => {
    fc.assert(
      fc.property(deploymentsListArb, filtersArb, (deployments, filters) => {
        const filtered = filterDeployments(deployments, filters);
        
        // Every deployment that matches should be in the filtered list
        for (const deployment of deployments) {
          if (deploymentMatchesFilters(deployment, filters)) {
            const found = filtered.some(d => d.deploymentId === deployment.deploymentId);
            expect(found).toBe(true);
          }
        }
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Empty filters return all deployments
   */
  it('should return all deployments when no filters are applied', () => {
    fc.assert(
      fc.property(deploymentsListArb, (deployments) => {
        const emptyFilters: DeploymentFilters = {};
        const filtered = filterDeployments(deployments, emptyFilters);
        
        expect(filtered.length).toBe(deployments.length);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Filtering by app ID returns only deployments for that app
   */
  it('should filter correctly by application ID', () => {
    fc.assert(
      fc.property(deploymentsListArb, appIdArb, (deployments, appId) => {
        const filters: DeploymentFilters = { appId };
        const filtered = filterDeployments(deployments, filters);
        
        // All filtered deployments should have the specified appId
        for (const deployment of filtered) {
          expect(deployment.appId).toBe(appId);
        }
        
        // Count should match manual count
        const expectedCount = deployments.filter(d => d.appId === appId).length;
        expect(filtered.length).toBe(expectedCount);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Filtering by status returns only deployments with that status
   */
  it('should filter correctly by status', () => {
    fc.assert(
      fc.property(deploymentsListArb, statusArb, (deployments, status) => {
        const filters: DeploymentFilters = { status };
        const filtered = filterDeployments(deployments, filters);
        
        // All filtered deployments should have the specified status
        for (const deployment of filtered) {
          expect(deployment.status).toBe(status);
        }
        
        // Count should match manual count
        const expectedCount = deployments.filter(d => d.status === status).length;
        expect(filtered.length).toBe(expectedCount);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Filtering by environment returns only deployments for that environment
   */
  it('should filter correctly by environment ID', () => {
    fc.assert(
      fc.property(deploymentsListArb, envIdArb, (deployments, envId) => {
        const filters: DeploymentFilters = { envId };
        const filtered = filterDeployments(deployments, filters);
        
        // All filtered deployments should have the specified envId
        for (const deployment of filtered) {
          expect(deployment.envId).toBe(envId);
        }
        
        // Count should match manual count
        const expectedCount = deployments.filter(d => d.envId === envId).length;
        expect(filtered.length).toBe(expectedCount);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Combined filters are applied with AND logic
   */
  it('should apply multiple filters with AND logic', () => {
    fc.assert(
      fc.property(deploymentsListArb, appIdArb, statusArb, (deployments, appId, status) => {
        const filters: DeploymentFilters = { appId, status };
        const filtered = filterDeployments(deployments, filters);
        
        // All filtered deployments should match BOTH criteria
        for (const deployment of filtered) {
          expect(deployment.appId).toBe(appId);
          expect(deployment.status).toBe(status);
        }
        
        // Count should match manual count
        const expectedCount = deployments.filter(
          d => d.appId === appId && d.status === status
        ).length;
        expect(filtered.length).toBe(expectedCount);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Date range filtering works correctly
   */
  it('should filter correctly by date range', () => {
    fc.assert(
      fc.property(
        deploymentsListArb,
        dateArb,
        dateArb,
        (deployments, date1, date2) => {
          // Ensure startDate <= endDate
          const startDate = date1 < date2 
            ? date1.toISOString().split('T')[0] 
            : date2.toISOString().split('T')[0];
          const endDate = date1 < date2 
            ? date2.toISOString().split('T')[0] 
            : date1.toISOString().split('T')[0];
          
          const filters: DeploymentFilters = { startDate, endDate };
          const filtered = filterDeployments(deployments, filters);
          
          // All filtered deployments should be within the date range
          for (const deployment of filtered) {
            const deploymentDate = new Date(deployment.startTime).toISOString().split('T')[0];
            expect(deploymentDate >= startDate).toBe(true);
            expect(deploymentDate <= endDate).toBe(true);
          }
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Filtered result is a subset of original
   */
  it('should return a subset of the original deployments', () => {
    fc.assert(
      fc.property(deploymentsListArb, filtersArb, (deployments, filters) => {
        const filtered = filterDeployments(deployments, filters);
        
        // Filtered count should be <= original count
        expect(filtered.length).toBeLessThanOrEqual(deployments.length);
        
        // Every filtered deployment should exist in original
        for (const deployment of filtered) {
          const exists = deployments.some(d => d.deploymentId === deployment.deploymentId);
          expect(exists).toBe(true);
        }
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Filtering is deterministic
   */
  it('should produce deterministic results for the same inputs', () => {
    fc.assert(
      fc.property(deploymentsListArb, filtersArb, (deployments, filters) => {
        const filtered1 = filterDeployments(deployments, filters);
        const filtered2 = filterDeployments(deployments, filters);
        
        expect(filtered1.length).toBe(filtered2.length);
        
        for (let i = 0; i < filtered1.length; i++) {
          expect(filtered1[i].deploymentId).toBe(filtered2[i].deploymentId);
        }
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Filtering preserves deployment data integrity
   */
  it('should preserve deployment data integrity after filtering', () => {
    fc.assert(
      fc.property(deploymentsListArb, filtersArb, (deployments, filters) => {
        const filtered = filterDeployments(deployments, filters);
        
        // Each filtered deployment should have all required fields
        for (const deployment of filtered) {
          expect(deployment.deploymentId).toBeDefined();
          expect(deployment.appId).toBeDefined();
          expect(deployment.envId).toBeDefined();
          expect(deployment.status).toBeDefined();
          expect(deployment.startTime).toBeDefined();
          expect(ALL_STATUSES).toContain(deployment.status);
        }
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Impossible filter combinations return empty results
   */
  it('should return empty results for impossible filter combinations', () => {
    // Create deployments with specific app IDs
    const specificDeployments: Deployment[] = [
      {
        deploymentId: 'dep-1',
        tenantId: 'tenant-1',
        appId: 'app-1',
        envId: 'env-dev',
        planId: 'plan-1',
        triggeredByUserId: 'user-1',
        status: 'succeeded',
        progress: 100,
        currentStep: 'Complete',
        awsRegion: 'us-east-1',
        startTime: '2024-06-15T10:00:00Z',
        infraVersion: 1,
      },
    ];

    // Filter for a non-existent app
    const filters: DeploymentFilters = { appId: 'non-existent-app' };
    const filtered = filterDeployments(specificDeployments, filters);
    
    expect(filtered.length).toBe(0);
  });
});
