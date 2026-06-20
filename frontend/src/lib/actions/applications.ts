'use server';

import { cookies } from 'next/headers';
import { revalidatePath } from 'next/cache';
import { redirect } from 'next/navigation';
import type { Application, CreateApplicationData, UpdateApplicationData } from '@/types';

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
 * Create a new application
 * Revalidates the applications list and redirects to the new application
 */
export async function createApplication(
  formData: FormData
): Promise<ActionResult<Application>> {
  const name = formData.get('name') as string;
  const description = formData.get('description') as string | null;
  const sourceType = formData.get('sourceType') as 'github' | 'zip';
  const techStack = formData.get('techStack') as string;

  if (!name || !sourceType || !techStack) {
    return { success: false, error: 'Name, source type, and tech stack are required' };
  }

  // Handle mock mode

  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  const data: CreateApplicationData = {
    name,
    description: description || undefined,
    sourceType,
    techStack,
  };

  // Parse source repo if GitHub
  if (sourceType === 'github') {
    const repoOwner = formData.get('repoOwner') as string;
    const repoName = formData.get('repoName') as string;
    const repoBranch = formData.get('repoBranch') as string;

    if (repoOwner && repoName) {
      data.sourceRepo = {
        owner: repoOwner,
        repo: repoName,
        branch: repoBranch || 'main',
      };
    }
  }

  // Parse environments if provided
  const environmentsJson = formData.get('environments') as string | null;
  if (environmentsJson) {
    try {
      data.environments = JSON.parse(environmentsJson);
    } catch {
      return { success: false, error: 'Invalid environments data' };
    }
  }

  try {
    const response = await fetch(`${API_URL}/applications`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify(data),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.message || 'Failed to create application'
      };
    }

    const app: Application = await response.json();

    revalidatePath('/applications');
    revalidatePath('/dashboard');
    redirect(`/applications/${app.appId}/deploy`);
  } catch (error) {
    // Check if it's a redirect (which throws in Next.js)
    if (error instanceof Error && error.message === 'NEXT_REDIRECT') {
      throw error;
    }
    return {
      success: false,
      error: 'An error occurred while creating the application'
    };
  }
}

/**
 * Update an existing application
 */
export async function updateApplication(
  appId: string,
  formData: FormData
): Promise<ActionResult<Application>> {
  const data: UpdateApplicationData = {};

  const name = formData.get('name') as string | null;
  const description = formData.get('description') as string | null;
  const techStack = formData.get('techStack') as string | null;

  if (name) data.name = name;
  if (description !== null) data.description = description || undefined;
  if (techStack) data.techStack = techStack;

  // Parse source repo if provided
  const repoOwner = formData.get('repoOwner') as string | null;
  const repoName = formData.get('repoName') as string | null;
  const repoBranch = formData.get('repoBranch') as string | null;

  if (repoOwner && repoName) {
    data.sourceRepo = {
      owner: repoOwner,
      repo: repoName,
      branch: repoBranch || 'main',
    };
  }

  // Handle mock mode

  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/applications/${appId}`, {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify(data),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.message || 'Failed to update application'
      };
    }

    const app: Application = await response.json();

    revalidatePath('/applications');
    revalidatePath(`/applications/${appId}`);
    revalidatePath('/dashboard');

    return { success: true, data: app };
  } catch (error) {
    return {
      success: false,
      error: 'An error occurred while updating the application'
    };
  }
}

/**
 * Delete an application
 * Queues an async background cleanup and returns status info.
 */
export async function deleteApplication(appId: string): Promise<ActionResult<{ status: string; taskId?: string; message?: string }>> {
  // Handle mock mode

  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/applications/${appId}`, {
      method: 'DELETE',
      headers: {
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.detail || errorData.message || 'Failed to delete application'
      };
    }

    const data = await response.json();
    revalidatePath('/applications');
    revalidatePath('/dashboard');

    return {
      success: true,
      data: {
        status: data.status || 'deleted',
        taskId: data.taskId,
        message: data.message,
      }
    };
  } catch (error) {
    return {
      success: false,
      error: 'An error occurred while deleting the application'
    };
  }
}

/**
 * Poll deletion status for an application.
 */
export async function getDeletionStatus(appId: string): Promise<ActionResult<{
  status: string;
  startedAt?: string;
  completedAt?: string;
  resourcesDeleted?: string[];
  resourcesFailed?: string[];
  error?: string;
  message?: string;
}>> {
  const token = await getAuthToken();
  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/applications/${appId}/deletion-status`, {
      headers: { 'Authorization': `Bearer ${token}` },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.detail || errorData.message || 'Failed to get deletion status'
      };
    }

    const data = await response.json();
    return { success: true, data };
  } catch {
    return { success: false, error: 'An error occurred while fetching deletion status' };
  }
}

/**
 * Create a new application from a ZIP file upload
 * Uploads the ZIP to S3, analyzes it, and creates the application
 */
export async function createApplicationWithZip(
  formData: FormData
): Promise<ActionResult<Application>> {
  const zipFile = formData.get('zipFile') as File | null;
  const name = formData.get('name') as string;
  const description = formData.get('description') as string | null;
  const techStack = formData.get('techStack') as string;
  const environments = formData.get('environments') as string;

  if (!zipFile || !name || !techStack) {
    return { success: false, error: 'ZIP file, name, and tech stack are required' };
  }

  // Handle mock mode

  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    // Create FormData for multipart upload
    const uploadFormData = new FormData();
    uploadFormData.append('zipFile', zipFile);
    uploadFormData.append('name', name);
    if (description) {
      uploadFormData.append('description', description);
    }
    uploadFormData.append('techStack', techStack);
    uploadFormData.append('environments', environments);

    const response = await fetch(`${API_URL}/applications/upload-zip`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${token}`,
        // Don't set Content-Type - browser will set it with boundary for multipart
      },
      body: uploadFormData,
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.detail || errorData.message || 'Failed to create application from ZIP'
      };
    }

    const app: Application = await response.json();

    revalidatePath('/applications');
    revalidatePath('/dashboard');
    redirect(`/applications/${app.appId}/deploy`);
  } catch (error) {
    // Check if it's a redirect (which throws in Next.js)
    if (error instanceof Error && error.message === 'NEXT_REDIRECT') {
      throw error;
    }
    console.error('Error creating application from ZIP:', error);
    return {
      success: false,
      error: 'An error occurred while creating the application'
    };
  }
}

/**
 * Analyze application code from GitHub repository
 * Fetches and analyzes repository contents to detect framework, dependencies, etc.
 */
export async function analyzeApplicationCode(appId: string): Promise<ActionResult<any>> {
  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/applications/${appId}/analyze`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.detail || 'Failed to analyze application code'
      };
    }

    const result = await response.json();

    revalidatePath(`/applications/${appId}`);
    revalidatePath(`/applications/${appId}/deploy`);

    return { success: true, data: result.analysis };
  } catch (error) {
    console.error('Error analyzing application:', error);
    return {
      success: false,
      error: 'An error occurred while analyzing the application'
    };
  }
}

/**
 * Get stored code analysis for an application
 */
export async function getApplicationAnalysis(appId: string): Promise<ActionResult<any>> {
  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/applications/${appId}/analysis`, {
      method: 'GET',
      headers: {
        'Authorization': `Bearer ${token}`,
      },
      cache: 'no-store',
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.detail || 'Failed to get application analysis'
      };
    }

    const result = await response.json();

    return { success: result.success, data: result.analysis };
  } catch (error) {
    console.error('Error getting application analysis:', error);
    return {
      success: false,
      error: 'An error occurred while getting the analysis'
    };
  }
}
