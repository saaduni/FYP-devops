'use client';

import { useMemo } from 'react';
import { useAuth } from '@/contexts/AuthContext';
import type { UserRole } from '@/types/user';

/**
 * Action types for RBAC permission checks
 */
export type RBACAction =
  | 'view'
  | 'create'
  | 'edit'
  | 'delete'
  | 'deploy'
  | 'rollback'
  | 'approve'
  | 'manage';

/**
 * Resource types for RBAC permission checks
 */
export type RBACResource =
  | 'dashboard'
  | 'applications'
  | 'deployments'
  | 'plans'
  | 'chat'
  | 'monitoring'
  | 'settings'
  | 'tenants'
  | 'users'
  | 'infrastructure';

/**
 * Permission matrix defining what each role can do
 * Requirements: 10.1
 */
const PERMISSIONS: Record<UserRole, Record<RBACResource, RBACAction[]>> = {
  admin: {
    dashboard: ['view'],
    applications: ['view', 'create', 'edit', 'delete', 'deploy'],
    deployments: ['view', 'deploy', 'rollback', 'approve'],
    plans: ['view', 'create', 'edit', 'delete', 'approve'],
    chat: ['view', 'create'],
    monitoring: ['view'],
    settings: ['view', 'edit'],
    tenants: ['view', 'create', 'edit', 'delete', 'manage'],
    users: ['view', 'create', 'edit', 'delete', 'manage'],
    infrastructure: ['view', 'edit'],
  },
  devops_engineer: {
    dashboard: ['view'],
    applications: ['view', 'create', 'edit', 'delete', 'deploy'],
    deployments: ['view', 'deploy', 'rollback', 'approve'],
    plans: ['view', 'create', 'edit', 'delete', 'approve'],
    chat: ['view', 'create'],
    monitoring: ['view'],
    settings: ['view', 'edit'],
    tenants: [],
    users: [],
    infrastructure: ['view', 'edit'],
  },
  developer: {
    dashboard: ['view'],
    applications: ['view', 'create', 'edit', 'deploy'],
    deployments: ['view', 'deploy'],
    plans: ['view', 'create'],
    chat: ['view', 'create'],
    monitoring: ['view'],
    settings: ['view', 'edit'],
    tenants: [],
    users: [],
    infrastructure: ['view'],
  },
  viewer: {
    dashboard: ['view'],
    applications: ['view'],
    deployments: ['view'],
    plans: ['view'],
    chat: ['view'],
    monitoring: ['view'],
    settings: ['view'],
    tenants: [],
    users: [],
    infrastructure: ['view'],
  },
};

/**
 * RBAC hook return type
 */
export interface UseRBACReturn {
  /** Check if user can perform action on resource */
  can: (action: RBACAction, resource: RBACResource) => boolean;
  /** Check if user cannot perform action on resource */
  cannot: (action: RBACAction, resource: RBACResource) => boolean;
  /** Current user role */
  role: UserRole | null;
  /** Is user an admin */
  isAdmin: boolean;
  /** Is user a DevOps engineer */
  isDevOps: boolean;
  /** Is user a developer */
  isDeveloper: boolean;
  /** Is user a viewer */
  isViewer: boolean;
  /** Can user view infrastructure diffs and raw plans */
  canViewDiffs: boolean;
  /** Can user perform deployment actions */
  canDeploy: boolean;
  /** Can user access admin pages */
  canAccessAdmin: boolean;
}

/**
 * Hook for role-based access control
 * Provides permission checking and role helper properties
 * Requirements: 10.1
 * 
 * @example
 * ```tsx
 * const { can, isAdmin, canDeploy } = useRBAC();
 * 
 * if (can('deploy', 'applications')) {
 *   // Show deploy button
 * }
 * 
 * if (isAdmin) {
 *   // Show admin menu
 * }
 * ```
 */
export function useRBAC(): UseRBACReturn {
  const { user } = useAuth();
  const role = user?.role ?? null;

  return useMemo(() => {
    /**
     * Check if user can perform action on resource
     */
    const can = (action: RBACAction, resource: RBACResource): boolean => {
      if (!role) return false;
      const permissions = PERMISSIONS[role]?.[resource] ?? [];
      return permissions.includes(action);
    };

    /**
     * Check if user cannot perform action on resource
     */
    const cannot = (action: RBACAction, resource: RBACResource): boolean => {
      return !can(action, resource);
    };

    // Role helper properties
    const isAdmin = role === 'admin';
    const isDevOps = role === 'devops_engineer';
    const isDeveloper = role === 'developer';
    const isViewer = role === 'viewer';

    // Derived permissions
    const canViewDiffs = isAdmin || isDevOps;
    const canDeploy = role !== null && role !== 'viewer';
    const canAccessAdmin = isAdmin;

    return {
      can,
      cannot,
      role,
      isAdmin,
      isDevOps,
      isDeveloper,
      isViewer,
      canViewDiffs,
      canDeploy,
      canAccessAdmin,
    };
  }, [role]);
}

/**
 * Pure function to check permissions without React context
 * Useful for server-side checks or testing
 */
export function checkPermission(
  role: UserRole | null,
  action: RBACAction,
  resource: RBACResource
): boolean {
  if (!role) return false;
  const permissions = PERMISSIONS[role]?.[resource] ?? [];
  return permissions.includes(action);
}

/**
 * Get all permissions for a role
 */
export function getPermissionsForRole(role: UserRole): Record<RBACResource, RBACAction[]> {
  return PERMISSIONS[role] ?? {};
}

/**
 * Check if a role can access admin pages
 */
export function canAccessAdminPages(role: UserRole | null): boolean {
  return role === 'admin';
}

/**
 * Check if a role can view infrastructure diffs
 * Requirements: 6.5, 10.4
 */
export function canViewInfrastructureDiffs(role: UserRole | null): boolean {
  return role === 'admin' || role === 'devops_engineer';
}

/**
 * Check if a role can perform deployment actions
 * Requirements: 10.3
 */
export function canPerformDeploymentActions(role: UserRole | null): boolean {
  return role !== null && role !== 'viewer';
}
