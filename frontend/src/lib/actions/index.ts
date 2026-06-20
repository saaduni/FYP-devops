/**
 * Central export for all server actions
 */

// Auth actions
export {
  login,
  loginWithGitHub,
  register,
  logout,
  getAuthToken,
} from './auth';

// Application actions
export {
  createApplication,
  updateApplication,
  deleteApplication,
} from './applications';

// Deployment actions
export {
  approvePlan,
  rollbackDeployment,
  discardPlan,
  generatePlan,
  cancelDeployment,
} from './deployments';

// Chat actions
export {
  createChatSession,
  sendMessage,
  archiveChatSession,
  deleteChatSession,
  updateChatContext,
} from './chat';

// Infrastructure actions
export {
  getEnvironmentResources,
  updateResource,
  getResource,
  deleteResource,
} from './infrastructure';

// Settings actions
export {
  updateProfile,
  uploadAvatar,
  changePassword,
  connectGitHub,
  disconnectGitHub,
  getGitHubIntegrationStatus,
} from './settings';

// Admin actions
export {
  createTenant,
  updateTenant,
  suspendTenant,
  reactivateTenant,
  inviteUser,
  updateUserRole,
  suspendUser,
  reactivateUser,
  deleteUser,
} from './admin';
