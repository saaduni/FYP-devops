import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { fetchTenants as fetchTenantsServer, fetchUsers as fetchUsersServer, fetchSubscriptionTiers as fetchSubscriptionTiersServer } from '@/lib/actions/admin-data';
import type { Tenant, User, UserRole, SubscriptionTier } from '@/types';

// ============================================
// Types
// ============================================

interface TenantWithDetails extends Tenant {
  primaryUser?: {
    uid: string;
    username: string;
    email: string;
  };
  subscriptionTier?: SubscriptionTier;
  usersCount?: number;
  applicationsCount?: number;
}

interface UserWithDetails extends User {
  tenantName?: string;
}

// ============================================
// Query Keys - centralized for cache invalidation
// ============================================

export const adminKeys = {
  all: ['admin'] as const,
  dashboard: () => [...adminKeys.all, 'dashboard'] as const,
  tenants: () => [...adminKeys.all, 'tenants'] as const,
  tenant: (id: string) => [...adminKeys.tenants(), id] as const,
  users: () => [...adminKeys.all, 'users'] as const,
  user: (id: string) => [...adminKeys.users(), id] as const,
  subscriptionTiers: () => [...adminKeys.all, 'subscriptionTiers'] as const,
};

// ============================================
// API Functions
// ============================================

async function fetchTenants(): Promise<TenantWithDetails[]> {
  return fetchTenantsServer();
}

async function fetchUsers(): Promise<UserWithDetails[]> {
  return fetchUsersServer();
}

async function fetchSubscriptionTiers(): Promise<SubscriptionTier[]> {
  return fetchSubscriptionTiersServer();
}

export interface DashboardStats {
  tenants: { total: number; active: number; suspended: number };
  users: { total: number; active: number; suspended: number };
  revenue: { monthly_estimated: number };
  subscriptions: { tier_distribution: Record<string, number> };
  roles: { distribution: Record<string, number> };
  deployments: { total: number };
  recent_signups_30d: number;
}

async function fetchDashboardStats(): Promise<DashboardStats> {
  const res = await fetch('/api/admin/dashboard-stats');
  if (!res.ok) throw new Error('Failed to fetch dashboard stats');
  return res.json();
}

// ============================================
// Tenant Hooks
// ============================================

export function useTenants() {
  return useQuery({
    queryKey: adminKeys.tenants(),
    queryFn: fetchTenants,
    staleTime: 30 * 1000, // 30 seconds
  });
}

export function useCreateTenant() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (data: {
      name: string;
      primaryUserEmail: string;
      subscriptionTierId: string;
    }) => {
      const res = await fetch('/api/admin/tenants', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
      });
      if (!res.ok) {
        const error = await res.json();
        throw new Error(error.message || 'Failed to create tenant');
      }
      return res.json();
    },
    onSuccess: () => {
      // Invalidate and refetch tenants list
      queryClient.invalidateQueries({ queryKey: adminKeys.tenants() });
    },
  });
}

export function useUpdateTenant() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({
      tenantId,
      data,
    }: {
      tenantId: string;
      data: { name?: string; subscriptionTierId?: string };
    }) => {
      const res = await fetch(`/api/admin/tenants/${tenantId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
      });
      if (!res.ok) {
        const error = await res.json();
        throw new Error(error.message || 'Failed to update tenant');
      }
      return res.json();
    },
    onSuccess: (_, { tenantId }) => {
      queryClient.invalidateQueries({ queryKey: adminKeys.tenants() });
      queryClient.invalidateQueries({ queryKey: adminKeys.tenant(tenantId) });
    },
  });
}

export function useSuspendTenant() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (tenantId: string) => {
      const res = await fetch(`/api/admin/tenants/${tenantId}/suspend`, {
        method: 'POST',
      });
      if (!res.ok) throw new Error('Failed to suspend tenant');
      return res.json();
    },
    // Optimistic update - update UI immediately
    onMutate: async (tenantId) => {
      await queryClient.cancelQueries({ queryKey: adminKeys.tenants() });
      const previousTenants = queryClient.getQueryData<TenantWithDetails[]>(adminKeys.tenants());

      queryClient.setQueryData<TenantWithDetails[]>(adminKeys.tenants(), (old) =>
        old?.map((t) => (t.tenantId === tenantId ? { ...t, status: 'suspended' as const } : t))
      );

      return { previousTenants };
    },
    onError: (_, __, context) => {
      // Rollback on error
      if (context?.previousTenants) {
        queryClient.setQueryData(adminKeys.tenants(), context.previousTenants);
      }
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: adminKeys.tenants() });
    },
  });
}

export function useActivateTenant() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (tenantId: string) => {
      const res = await fetch(`/api/admin/tenants/${tenantId}/activate`, {
        method: 'POST',
      });
      if (!res.ok) throw new Error('Failed to activate tenant');
      return res.json();
    },
    // Optimistic update
    onMutate: async (tenantId) => {
      await queryClient.cancelQueries({ queryKey: adminKeys.tenants() });
      const previousTenants = queryClient.getQueryData<TenantWithDetails[]>(adminKeys.tenants());

      queryClient.setQueryData<TenantWithDetails[]>(adminKeys.tenants(), (old) =>
        old?.map((t) => (t.tenantId === tenantId ? { ...t, status: 'active' as const } : t))
      );

      return { previousTenants };
    },
    onError: (_, __, context) => {
      if (context?.previousTenants) {
        queryClient.setQueryData(adminKeys.tenants(), context.previousTenants);
      }
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: adminKeys.tenants() });
    },
  });
}

// ============================================
// User Hooks
// ============================================

export function useUsers() {
  return useQuery({
    queryKey: adminKeys.users(),
    queryFn: fetchUsers,
    staleTime: 30 * 1000,
  });
}

export function useInviteUser() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (data: {
      email: string;
      role: UserRole;
      tenantId?: string;
    }) => {
      const res = await fetch('/api/admin/users/invite', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
      });
      if (!res.ok) {
        const error = await res.json();
        throw new Error(error.message || 'Failed to invite user');
      }
      return res.json();
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: adminKeys.users() });
    },
  });
}

export function useUpdateUserRole() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({ userId, role }: { userId: string; role: UserRole }) => {
      const res = await fetch(`/api/admin/users/${userId}/role`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ role }),
      });
      if (!res.ok) {
        const error = await res.json();
        throw new Error(error.message || 'Failed to update role');
      }
      return res.json();
    },
    // Optimistic update
    onMutate: async ({ userId, role }) => {
      await queryClient.cancelQueries({ queryKey: adminKeys.users() });
      const previousUsers = queryClient.getQueryData<UserWithDetails[]>(adminKeys.users());

      queryClient.setQueryData<UserWithDetails[]>(adminKeys.users(), (old) =>
        old?.map((u) => (u.uid === userId ? { ...u, role } : u))
      );

      return { previousUsers };
    },
    onError: (_, __, context) => {
      if (context?.previousUsers) {
        queryClient.setQueryData(adminKeys.users(), context.previousUsers);
      }
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: adminKeys.users() });
    },
  });
}

export function useSuspendUser() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (userId: string) => {
      const res = await fetch(`/api/admin/users/${userId}/suspend`, {
        method: 'POST',
      });
      if (!res.ok) throw new Error('Failed to suspend user');
      return res.json();
    },
    // Optimistic update
    onMutate: async (userId) => {
      await queryClient.cancelQueries({ queryKey: adminKeys.users() });
      const previousUsers = queryClient.getQueryData<UserWithDetails[]>(adminKeys.users());

      queryClient.setQueryData<UserWithDetails[]>(adminKeys.users(), (old) =>
        old?.map((u) => (u.uid === userId ? { ...u, status: 'suspended' as const } : u))
      );

      return { previousUsers };
    },
    onError: (_, __, context) => {
      if (context?.previousUsers) {
        queryClient.setQueryData(adminKeys.users(), context.previousUsers);
      }
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: adminKeys.users() });
    },
  });
}

export function useReactivateUser() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (userId: string) => {
      const res = await fetch(`/api/admin/users/${userId}/reactivate`, {
        method: 'POST',
      });
      if (!res.ok) throw new Error('Failed to reactivate user');
      return res.json();
    },
    // Optimistic update
    onMutate: async (userId) => {
      await queryClient.cancelQueries({ queryKey: adminKeys.users() });
      const previousUsers = queryClient.getQueryData<UserWithDetails[]>(adminKeys.users());

      queryClient.setQueryData<UserWithDetails[]>(adminKeys.users(), (old) =>
        old?.map((u) => (u.uid === userId ? { ...u, status: 'active' as const } : u))
      );

      return { previousUsers };
    },
    onError: (_, __, context) => {
      if (context?.previousUsers) {
        queryClient.setQueryData(adminKeys.users(), context.previousUsers);
      }
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: adminKeys.users() });
    },
  });
}

export function useDeleteUser() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (userId: string) => {
      const res = await fetch(`/api/admin/users/${userId}`, {
        method: 'DELETE',
      });
      if (!res.ok) throw new Error('Failed to delete user');
      return res.json();
    },
    // Optimistic update - remove from list immediately
    onMutate: async (userId) => {
      await queryClient.cancelQueries({ queryKey: adminKeys.users() });
      const previousUsers = queryClient.getQueryData<UserWithDetails[]>(adminKeys.users());

      queryClient.setQueryData<UserWithDetails[]>(adminKeys.users(), (old) =>
        old?.filter((u) => u.uid !== userId)
      );

      return { previousUsers };
    },
    onError: (_, __, context) => {
      if (context?.previousUsers) {
        queryClient.setQueryData(adminKeys.users(), context.previousUsers);
      }
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: adminKeys.users() });
    },
  });
}

// ============================================
// Subscription Tiers Hook
// ============================================

export function useSubscriptionTiers() {
  return useQuery({
    queryKey: adminKeys.subscriptionTiers(),
    queryFn: fetchSubscriptionTiers,
    staleTime: 5 * 60 * 1000, // 5 minutes - tiers don't change often
  });
}

// ============================================
// Dashboard Stats Hook
// ============================================

export function useDashboardStats() {
  return useQuery({
    queryKey: adminKeys.dashboard(),
    queryFn: fetchDashboardStats,
    staleTime: 60 * 1000, // 1 minute
  });
}
