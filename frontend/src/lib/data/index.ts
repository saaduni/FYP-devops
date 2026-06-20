/**
 * Central export for all data fetching functions
 * These functions are designed for use in Server Components
 */

// Application data
export {
  getApplications,
  getApplication,
  getEnvironments,
  getEnvironment,
  getApplicationStats,
} from './applications';

// Deployment data
export {
  getDeployments,
  getDeployment,
  getRecentDeployments,
  getDeploymentLogs,
  getPlan,
  getDeploymentStats,
  getApplicationDeployments,
  // F2 canonical fetchers
  getDeploymentCanonical,
  getDeploymentLogsCanonical,
} from './deployments';
export type { CanonicalDeployment } from './deployments';

// Metrics data
export {
  getMetrics,
  getMetricSeries,
  getCostSummary,
  getEnvironmentCosts,
  getServiceHealth,
  getIncidents,
  getRecommendations,
  getDashboardStats,
} from './metrics';

// Chat data
export {
  getChatSessions,
  getChatSession,
  getChatMessages,
} from './chat';

// Admin data
export {
  getTenants,
  getTenant,
  getUsers,
  getUser,
  getSubscriptionTiers,
} from './admin';
export type { TenantWithDetails, UserWithDetails } from './admin';

// Canonical adapters + deployment-truth resolver (F1)
export {
  adaptApplicationDeploymentSummary,
  adaptDeploymentLogsResponse,
  adaptDeploymentSummary,
  adaptDeploymentTimeline,
  adaptMonitoringTarget,
} from './adapters';
export {
  resolveDeploymentDisplay,
  resolveFromApplication,
  resolveFromSummary,
} from './deployment-truth';
export type { DisplayState } from './deployment-truth';
