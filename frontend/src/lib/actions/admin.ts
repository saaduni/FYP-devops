'use server';

import { cookies } from 'next/headers';
import { revalidatePath } from 'next/cache';
import type { UserRole, UserStatus } from '@/types';

const API_URL = process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

export interface ActionResult {
  success: boolean;
  error?: string;
}

/**
 * Get the auth token from cookies
 */
async function getAuthToken(): Promise<string | undefined> {
  const cookieStore = await cookies();
  return cookieStore.get('auth_token')?.value;
}

// ============================================
// Tenant Management Actions
// Requirements: 12.1, 12.2
// ============================================

/**
 * Create a new tenant
 */
export async function createTenant(formData: FormData): Promise<ActionResult> {
  const name = formData.get('name') as string;
  const primaryUserEmail = formData.get('primaryUserEmail') as string;
  const subscriptionTierId = formData.get('subscriptionTierId') as string;

  if (!name || !primaryUserEmail || !subscriptionTierId) {
    return { success: false, error: 'Name, primary user email, and subscription tier are required' };
  }

  // Handle mock mode

  const token = await getAuthToken();
  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/admin/tenants`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ name, primaryUserEmail, subscriptionTierId }),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.message || 'Failed to create tenant' };
    }

    revalidatePath('/admin/tenants');
    return { success: true };
  } catch (error) {
    return { success: false, error: 'An error occurred while creating the tenant' };
  }
}

/**
 * Update an existing tenant
 */
export async function updateTenant(
  tenantId: string,
  formData: FormData
): Promise<ActionResult> {
  const name = formData.get('name') as string;
  const subscriptionTierId = formData.get('subscriptionTierId') as string;

  // Handle mock mode

  const token = await getAuthToken();
  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/admin/tenants/${tenantId}`, {
      method: 'PATCH',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        name: name || undefined,
        subscriptionTierId: subscriptionTierId || undefined
      }),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.message || 'Failed to update tenant' };
    }

    revalidatePath('/admin/tenants');
    return { success: true };
  } catch (error) {
    return { success: false, error: 'An error occurred while updating the tenant' };
  }
}

/**
 * Suspend a tenant
 */
export async function suspendTenant(tenantId: string): Promise<ActionResult> {
  // Handle mock mode

  const token = await getAuthToken();
  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/admin/tenants/${tenantId}/suspend`, {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${token}` },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.message || 'Failed to suspend tenant' };
    }

    revalidatePath('/admin/tenants');
    return { success: true };
  } catch (error) {
    return { success: false, error: 'An error occurred while suspending the tenant' };
  }
}

/**
 * Reactivate a suspended tenant
 */
export async function reactivateTenant(tenantId: string): Promise<ActionResult> {
  // Handle mock mode

  const token = await getAuthToken();
  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/admin/tenants/${tenantId}/reactivate`, {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${token}` },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.message || 'Failed to reactivate tenant' };
    }

    revalidatePath('/admin/tenants');
    return { success: true };
  } catch (error) {
    return { success: false, error: 'An error occurred while reactivating the tenant' };
  }
}

// ============================================
// User Management Actions
// Requirements: 12.3, 12.4
// ============================================

/**
 * Invite a new user to a tenant
 */
export async function inviteUser(formData: FormData): Promise<ActionResult> {
  const email = formData.get('email') as string;
  const role = formData.get('role') as UserRole;
  const tenantId = formData.get('tenantId') as string;

  if (!email || !role) {
    return { success: false, error: 'Email and role are required' };
  }

  // Handle mock mode

  const token = await getAuthToken();
  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/admin/users/invite`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ email, role, tenantId: tenantId || undefined }),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.message || 'Failed to invite user' };
    }

    revalidatePath('/admin/users');
    return { success: true };
  } catch (error) {
    return { success: false, error: 'An error occurred while inviting the user' };
  }
}

/**
 * Update a user's role
 */
export async function updateUserRole(
  userId: string,
  role: UserRole
): Promise<ActionResult> {
  // Handle mock mode

  const token = await getAuthToken();
  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/admin/users/${userId}/role`, {
      method: 'PATCH',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ role }),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.message || 'Failed to update user role' };
    }

    revalidatePath('/admin/users');
    return { success: true };
  } catch (error) {
    return { success: false, error: 'An error occurred while updating the user role' };
  }
}

/**
 * Suspend a user account
 */
export async function suspendUser(userId: string): Promise<ActionResult> {
  // Handle mock mode

  const token = await getAuthToken();
  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/admin/users/${userId}/suspend`, {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${token}` },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.message || 'Failed to suspend user' };
    }

    revalidatePath('/admin/users');
    return { success: true };
  } catch (error) {
    return { success: false, error: 'An error occurred while suspending the user' };
  }
}

/**
 * Reactivate a suspended user account
 */
export async function reactivateUser(userId: string): Promise<ActionResult> {
  // Handle mock mode

  const token = await getAuthToken();
  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/admin/users/${userId}/reactivate`, {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${token}` },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.message || 'Failed to reactivate user' };
    }

    revalidatePath('/admin/users');
    return { success: true };
  } catch (error) {
    return { success: false, error: 'An error occurred while reactivating the user' };
  }
}

/**
 * Delete a user account
 */
export async function deleteUser(userId: string): Promise<ActionResult> {
  // Handle mock mode

  const token = await getAuthToken();
  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/admin/users/${userId}`, {
      method: 'DELETE',
      headers: { 'Authorization': `Bearer ${token}` },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.message || 'Failed to delete user' };
    }

    revalidatePath('/admin/users');
    return { success: true };
  } catch (error) {
    return { success: false, error: 'An error occurred while deleting the user' };
  }
}
