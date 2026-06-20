import { cookies } from 'next/headers';
import type { User, Tenant, SubscriptionTier } from '@/types';

const API_URL = process.env.API_URL || 'http://localhost:8000/api';

/**
 * Get the auth token from cookies
 */
async function getAuthToken(): Promise<string | undefined> {
  const cookieStore = await cookies();
  return cookieStore.get('auth_token')?.value;
}

// ============================================
// Tenant Data Fetching
// Requirements: 12.1, 12.2
// ============================================

export interface TenantWithDetails extends Tenant {
  primaryUser?: {
    uid: string;
    username: string;
    email: string;
  };
  subscriptionTier?: SubscriptionTier;
  usersCount?: number;
  applicationsCount?: number;
}

/**
 * Fetch all tenants (admin only)
 */
export async function getTenants(): Promise<TenantWithDetails[]> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(`${API_URL}/admin/tenants`, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { revalidate: 30, tags: ['tenants'] },
  });

  if (!response.ok) {
    if (response.status === 403) {
      throw new Error('Admin access required');
    }
    throw new Error('Failed to fetch tenants');
  }

  return response.json();
}

/**
 * Fetch a single tenant by ID
 */
export async function getTenant(tenantId: string): Promise<TenantWithDetails> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(`${API_URL}/admin/tenants/${tenantId}`, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { tags: [`tenant-${tenantId}`] },
  });

  if (!response.ok) {
    if (response.status === 404) {
      throw new Error('Tenant not found');
    }
    if (response.status === 403) {
      throw new Error('Admin access required');
    }
    throw new Error('Failed to fetch tenant');
  }

  return response.json();
}

// ============================================
// User Data Fetching
// Requirements: 12.3, 12.4
// ============================================

export interface UserWithDetails extends User {
  tenantName?: string;
}

/**
 * Fetch all users (admin only)
 */
export async function getUsers(): Promise<UserWithDetails[]> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(`${API_URL}/admin/users`, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { revalidate: 30, tags: ['users'] },
  });

  if (!response.ok) {
    if (response.status === 403) {
      throw new Error('Admin access required');
    }
    throw new Error('Failed to fetch users');
  }

  return response.json();
}

/**
 * Fetch a single user by ID
 */
export async function getUser(userId: string): Promise<UserWithDetails> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(`${API_URL}/admin/users/${userId}`, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { tags: [`user-${userId}`] },
  });

  if (!response.ok) {
    if (response.status === 404) {
      throw new Error('User not found');
    }
    if (response.status === 403) {
      throw new Error('Admin access required');
    }
    throw new Error('Failed to fetch user');
  }

  return response.json();
}

// ============================================
// Subscription Tiers Data Fetching
// ============================================

/**
 * Fetch all subscription tiers
 */
export async function getSubscriptionTiers(): Promise<SubscriptionTier[]> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(`${API_URL}/admin/subscription-tiers`, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { revalidate: 300 }, // Cache for 5 minutes
  });

  if (!response.ok) {
    throw new Error('Failed to fetch subscription tiers');
  }

  return response.json();
}
