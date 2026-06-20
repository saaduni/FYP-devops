'use server';

import { cookies } from 'next/headers';
import { revalidatePath } from 'next/cache';
import type { ProvisionedResource, ResourceChanges, DeploymentPlan } from '@/types';

const API_URL = process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

export interface ActionResult<T = void> {
  success: boolean;
  data?: T;
  error?: string;
}

/**
 * Get the auth token from cookies
 */
async function getAuthToken(): Promise<string | undefined> {
  const cookieStore = await cookies();
  return cookieStore.get('auth_token')?.value;
}

/**
 * Get all resources for an environment
 */
export async function getEnvironmentResources(
  envId: string
): Promise<ActionResult<ProvisionedResource[]>> {
  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  if (!envId) {
    return { success: false, error: 'Environment ID is required' };
  }

  try {
    const response = await fetch(`${API_URL}/environments/${envId}/resources`, {
      headers: {
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.message || 'Failed to fetch resources'
      };
    }

    const resources: ProvisionedResource[] = await response.json();
    return { success: true, data: resources };
  } catch (error) {
    return {
      success: false,
      error: 'An error occurred while fetching resources'
    };
  }
}

/**
 * Update a resource configuration
 * This generates a new deployment plan for approval
 */
export async function updateResource(
  changes: ResourceChanges
): Promise<ActionResult<DeploymentPlan>> {
  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  if (!changes.resourceId) {
    return { success: false, error: 'Resource ID is required' };
  }

  try {
    const response = await fetch(`${API_URL}/resources/${changes.resourceId}`, {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify(changes.changes),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.message || 'Failed to update resource'
      };
    }

    const plan: DeploymentPlan = await response.json();

    revalidatePath('/infrastructure');
    revalidatePath('/plans');

    return { success: true, data: plan };
  } catch (error) {
    return {
      success: false,
      error: 'An error occurred while updating the resource'
    };
  }
}

/**
 * Get a single resource by ID
 */
export async function getResource(
  resourceId: string
): Promise<ActionResult<ProvisionedResource>> {
  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  if (!resourceId) {
    return { success: false, error: 'Resource ID is required' };
  }

  try {
    const response = await fetch(`${API_URL}/resources/${resourceId}`, {
      headers: {
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.message || 'Failed to fetch resource'
      };
    }

    const resource: ProvisionedResource = await response.json();
    return { success: true, data: resource };
  } catch (error) {
    return {
      success: false,
      error: 'An error occurred while fetching the resource'
    };
  }
}

/**
 * Delete a resource
 * This generates a new deployment plan for approval
 */
export async function deleteResource(
  resourceId: string
): Promise<ActionResult<DeploymentPlan>> {
  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  if (!resourceId) {
    return { success: false, error: 'Resource ID is required' };
  }

  try {
    const response = await fetch(`${API_URL}/resources/${resourceId}`, {
      method: 'DELETE',
      headers: {
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.message || 'Failed to delete resource'
      };
    }

    const plan: DeploymentPlan = await response.json();

    revalidatePath('/infrastructure');
    revalidatePath('/plans');

    return { success: true, data: plan };
  } catch (error) {
    return {
      success: false,
      error: 'An error occurred while deleting the resource'
    };
  }
}
