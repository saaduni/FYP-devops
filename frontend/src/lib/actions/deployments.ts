'use server';

import { cookies } from 'next/headers';
import { revalidatePath } from 'next/cache';
import { redirect } from 'next/navigation';
import type { Deployment, DeploymentPlan } from '@/types';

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
 * Approve a deployment plan and start deployment
 * Redirects to the deployment detail page on success
 */
export async function approvePlan(planId: string): Promise<ActionResult<Deployment>> {
  if (!planId) {
    return { success: false, error: 'Plan ID is required' };
  }

  // Handle mock mode

  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/plans/${planId}/approve`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.message || 'Failed to approve plan'
      };
    }

    const deployment: Deployment = await response.json();

    revalidatePath('/deployments');
    revalidatePath('/dashboard');
    redirect(`/deployments/${deployment.deploymentId}`);
  } catch (error) {
    // Check if it's a redirect (which throws in Next.js)
    if (error instanceof Error && error.message === 'NEXT_REDIRECT') {
      throw error;
    }
    return {
      success: false,
      error: 'An error occurred while approving the plan'
    };
  }
}

/**
 * Rollback a deployment to a previous version
 */
export async function rollbackDeployment(
  deploymentId: string,
  targetDeploymentId: string
): Promise<ActionResult<Deployment>> {
  if (!deploymentId || !targetDeploymentId) {
    return { success: false, error: 'Deployment ID and target deployment ID are required' };
  }

  // Handle mock mode

  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/deployments/${deploymentId}/rollback`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify({ targetDeploymentId }),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.message || 'Failed to rollback deployment'
      };
    }

    const newDeployment: Deployment = await response.json();

    revalidatePath('/deployments');
    revalidatePath(`/deployments/${deploymentId}`);
    revalidatePath('/dashboard');
    redirect(`/deployments/${newDeployment.deploymentId}`);
  } catch (error) {
    // Check if it's a redirect (which throws in Next.js)
    if (error instanceof Error && error.message === 'NEXT_REDIRECT') {
      throw error;
    }
    return {
      success: false,
      error: 'An error occurred while rolling back the deployment'
    };
  }
}

/**
 * Discard a deployment plan
 */
export async function discardPlan(planId: string): Promise<ActionResult> {
  if (!planId) {
    return { success: false, error: 'Plan ID is required' };
  }

  // Handle mock mode

  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/plans/${planId}`, {
      method: 'DELETE',
      headers: {
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.message || 'Failed to discard plan'
      };
    }

    revalidatePath('/chat');

    return { success: true };
  } catch (error) {
    return {
      success: false,
      error: 'An error occurred while discarding the plan'
    };
  }
}

/**
 * Generate a new deployment plan
 */
export async function generatePlan(
  appId: string,
  envId: string,
  intent: string
): Promise<ActionResult<DeploymentPlan>> {
  if (!appId || !envId || !intent) {
    return { success: false, error: 'Application ID, environment ID, and intent are required' };
  }

  // Handle mock mode

  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/plans/generate`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify({ appId, envId, intent }),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.message || 'Failed to generate plan'
      };
    }

    const plan: DeploymentPlan = await response.json();

    return { success: true, data: plan };
  } catch (error) {
    return {
      success: false,
      error: 'An error occurred while generating the plan'
    };
  }
}

/**
 * Cancel a running deployment
 */
export async function cancelDeployment(deploymentId: string): Promise<ActionResult> {
  if (!deploymentId) {
    return { success: false, error: 'Deployment ID is required' };
  }

  // Handle mock mode

  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/deployments/${deploymentId}/cancel`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.message || 'Failed to cancel deployment'
      };
    }

    revalidatePath('/deployments');
    revalidatePath(`/deployments/${deploymentId}`);
    revalidatePath('/dashboard');

    return { success: true };
  } catch (error) {
    return {
      success: false,
      error: 'An error occurred while cancelling the deployment'
    };
  }
}

// ---------------------------------------------------------------------------
// Smart Deployment Mode actions
// ---------------------------------------------------------------------------

/**
 * Classify an application's repository structure
 */
export async function classifyApp(appId: string): Promise<ActionResult<{
  repo_mode: string;
  components: any[];
  is_fullstack_coupled: boolean;
  reasoning: string;
}>> {
  if (!appId) {
    return { success: false, error: 'Application ID is required' };
  }

  const token = await getAuthToken();
  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/applications/${appId}/classify`, {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${token}` },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to classify application' };
    }

    const data = await response.json();
    revalidatePath(`/applications/${appId}`);
    return { success: true, data };
  } catch (error) {
    return { success: false, error: 'An error occurred while classifying the application' };
  }
}

/**
 * Get deployment options for an application based on repo mode and user technical level
 */
export async function getDeploymentOptions(appId: string): Promise<ActionResult<any>> {
  if (!appId) {
    return { success: false, error: 'Application ID is required' };
  }

  const token = await getAuthToken();
  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/applications/${appId}/deployment-options`, {
      method: 'GET',
      headers: { 'Authorization': `Bearer ${token}` },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to get deployment options' };
    }

    const data = await response.json();
    return { success: true, data };
  } catch (error) {
    return { success: false, error: 'An error occurred while getting deployment options' };
  }
}

/**
 * Deploy a full-stack application (frontend + backend together)
 */
export async function deployFullstack(params: {
  appId: string;
  componentIds?: string[];
  deploymentType?: string;
  instanceType?: string;
  region?: string;
}): Promise<ActionResult<any>> {
  if (!params.appId) {
    return { success: false, error: 'Application ID is required' };
  }

  const token = await getAuthToken();
  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/deployments/fullstack`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify({
        app_id: params.appId,
        component_ids: params.componentIds || [],
        deployment_type: params.deploymentType || 'auto',
        instance_type: params.instanceType || 't3.micro',
        region: params.region || 'us-east-1',
      }),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to create full-stack deployment' };
    }

    const data = await response.json();
    revalidatePath('/deployments');
    revalidatePath(`/applications/${params.appId}`);
    return { success: true, data };
  } catch (error) {
    return { success: false, error: 'An error occurred while creating full-stack deployment' };
  }
}

/**
 * Redeploy a single component within an existing full-stack deployment
 */
export async function redeployComponent(
  deploymentId: string,
  componentId: string
): Promise<ActionResult<any>> {
  if (!deploymentId || !componentId) {
    return { success: false, error: 'Deployment ID and component ID are required' };
  }

  const token = await getAuthToken();
  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(
      `${API_URL}/deployments/${deploymentId}/redeploy-component/${componentId}`,
      {
        method: 'POST',
        headers: { 'Authorization': `Bearer ${token}` },
      }
    );

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to redeploy component' };
    }

    const data = await response.json();
    revalidatePath('/deployments');
    revalidatePath(`/deployments/${deploymentId}`);
    return { success: true, data };
  } catch (error) {
    return { success: false, error: 'An error occurred while redeploying component' };
  }
}

/**
 * Get application components with their deployment status
 */
export async function getApplicationComponents(appId: string): Promise<ActionResult<any>> {
  if (!appId) {
    return { success: false, error: 'Application ID is required' };
  }

  const token = await getAuthToken();
  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/applications/${appId}/components`, {
      method: 'GET',
      headers: { 'Authorization': `Bearer ${token}` },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to get components' };
    }

    const data = await response.json();
    return { success: true, data };
  } catch (error) {
    return { success: false, error: 'An error occurred while getting components' };
  }
}

/**
 * Get deployment logs, optionally filtered by component
 */
export async function getDeploymentLogs(params: {
  deploymentId: string;
  componentId?: string;
  stage?: string;
  limit?: number;
}): Promise<ActionResult<any>> {
  if (!params.deploymentId) {
    return { success: false, error: 'Deployment ID is required' };
  }

  const token = await getAuthToken();
  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const queryParams = new URLSearchParams();
    if (params.componentId) queryParams.set('component_id', params.componentId);
    if (params.stage) queryParams.set('stage', params.stage);
    if (params.limit) queryParams.set('limit', String(params.limit));

    const qs = queryParams.toString();
    const url = `${API_URL}/deployments/${params.deploymentId}/logs${qs ? `?${qs}` : ''}`;

    const response = await fetch(url, {
      method: 'GET',
      headers: { 'Authorization': `Bearer ${token}` },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to get logs' };
    }

    const data = await response.json();
    return { success: true, data };
  } catch (error) {
    return { success: false, error: 'An error occurred while getting deployment logs' };
  }
}
