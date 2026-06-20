/**
 * Unit tests for {@link DeploymentResumeBanner}.
 *
 * Covers the three visibility branches that drive resume UX:
 *   1. active run present   -> blue banner with "Resume" CTA to the run
 *   2. no active + failure  -> red banner with "View failure" CTA
 *   3. otherwise            -> renders nothing (falsy)
 */

import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';

import { DeploymentResumeBanner } from '@/components/deployments/DeploymentResumeBanner';
import type { DisplayState } from '@/lib/deployment-truth';

// Lightweight matchers so the test file doesn't depend on
// @testing-library/jest-dom (not installed in this project's vitest setup).
const hasText = (node: HTMLElement | null | undefined) =>
  !!node && node.textContent !== null;
const hrefOf = (node: HTMLElement) =>
  node.getAttribute('href');

function baseDisplay(overrides: Partial<DisplayState> = {}): DisplayState {
  return {
    status: 'succeeded',
    badge: { variant: 'success', live: false },
    label: 'Ready',
    productionUrl: null,
    lastDeployedAt: null,
    hasActiveDeployment: false,
    activeDeploymentCount: 0,
    activeDeployment: null,
    hasFailureBadge: false,
    latestFailedDeployment: null,
    resumeDeploymentId: null,
    resumeHref: '/applications/a1',
    deploymentHealth: 'healthy',
    monitoringStatus: 'available',
    costStatus: 'available',
    monitoringTarget: null,
    source: 'summary',
    isEmpty: false,
    ...overrides,
  };
}

describe('DeploymentResumeBanner', () => {
  it('renders nothing for a healthy, idle application', () => {
    const { container } = render(
      <DeploymentResumeBanner display={baseDisplay()} />,
    );
    expect(container.firstChild).toBeNull();
  });

  it('renders nothing for an empty (never-deployed) application', () => {
    const { container } = render(
      <DeploymentResumeBanner
        display={baseDisplay({
          isEmpty: true,
          hasFailureBadge: false,
          hasActiveDeployment: false,
        })}
      />,
    );
    expect(container.firstChild).toBeNull();
  });

  it('shows a Resume CTA when an active deployment exists', () => {
    render(
      <DeploymentResumeBanner
        appName="My App"
        display={baseDisplay({
          status: 'running',
          label: 'Deploying',
          hasActiveDeployment: true,
          activeDeploymentCount: 1,
          resumeDeploymentId: 'd-active',
          resumeHref: '/deployments/d-active',
          badge: { variant: 'info', live: true },
        })}
      />,
    );

    expect(hasText(screen.getByText(/deployment in progress for my app/i))).toBe(true);
    const cta = screen.getByRole('link', { name: /resume/i });
    expect(hrefOf(cta)).toBe('/deployments/d-active');
  });

  it('pluralizes the title when multiple active runs exist', () => {
    render(
      <DeploymentResumeBanner
        display={baseDisplay({
          hasActiveDeployment: true,
          activeDeploymentCount: 3,
          resumeHref: '/x',
        })}
      />,
    );
    expect(hasText(screen.getByText(/3 deployments in progress/i))).toBe(true);
  });

  it('shows a failure CTA when the latest run failed and nothing is active', () => {
    render(
      <DeploymentResumeBanner
        appName="My App"
        display={baseDisplay({
          status: 'failed',
          label: 'Failed',
          hasFailureBadge: true,
          latestFailedDeployment: {
            deploymentId: 'd-fail',
            appId: 'a1',
            userId: 'u1',
            status: 'failed',
            rawStatus: 'failed',
            progress: 0,
            currentStep: null,
            url: null,
            deploymentMode: null,
            isProduction: false,
            isActive: false,
            isRollback: false,
            version: null,
            commitSha: null,
            commitMessage: null,
            branch: null,
            trigger: null,
            createdAt: null,
            updatedAt: null,
            completedAt: null,
            errorDetails: 'ECS task failed health check',
          },
          resumeHref: '/deployments/d-fail',
          badge: { variant: 'error', live: false },
        })}
      />,
    );

    expect(hasText(screen.getByText(/last deployment of my app failed/i))).toBe(true);
    expect(hasText(screen.getByText(/ecs task failed health check/i))).toBe(true);
    expect(hrefOf(screen.getByRole('link', { name: /view failure/i }))).toBe(
      '/deployments/d-fail',
    );
  });

  it('prefers the active banner over the failure banner when both are set', () => {
    render(
      <DeploymentResumeBanner
        display={baseDisplay({
          hasActiveDeployment: true,
          activeDeploymentCount: 1,
          hasFailureBadge: true,
          resumeHref: '/x',
        })}
      />,
    );
    expect(screen.getByRole('link', { name: /resume/i })).toBeTruthy();
    expect(screen.queryByRole('link', { name: /view failure/i })).toBeNull();
  });
});
