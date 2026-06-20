/**
 * Custom hooks exports
 */

export {
  useRBAC,
  checkPermission,
  getPermissionsForRole,
  canAccessAdminPages,
  canViewInfrastructureDiffs,
  canPerformDeploymentActions,
  type RBACAction,
  type RBACResource,
  type UseRBACReturn,
} from "./useRBAC";

export {
  useKeyboardShortcuts,
  useGlobalShortcut,
  getGlobalShortcuts,
  COMMON_SHORTCUTS,
  type KeyboardShortcut,
} from "./useKeyboardShortcuts";

export {
  useFocusTrap,
  useFocusRestore,
  useRovingTabIndex,
  getFocusableElements,
  isFocusable,
} from "./useFocusManagement";

export {
  usePollingFallback,
  useRouterPolling,
  type UsePollingFallbackOptions,
  type UsePollingFallbackReturn,
} from "./usePollingFallback";

export {
  useWebSocketWithFallback,
  type ConnectionStatus,
  type UseWebSocketWithFallbackOptions,
  type UseWebSocketWithFallbackReturn,
} from "./useWebSocketWithFallback";

export {
  useApplicationEvents,
  type ApplicationEventMessage,
} from "./useApplicationEvents";
