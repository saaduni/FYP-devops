'use server';

import { cookies } from 'next/headers';

const API_URL = process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

export interface TechnicalLevelResponse {
  technical_level: string;
  updated_at: string;
}

export interface RegionResponse {
  default_region: string;
  region_auto_detect: boolean;
  updated_at: string;
}

export interface CostThresholdResponse {
  cost_threshold_alert: number;
  updated_at: string;
}

export interface BudgetResponse {
  monthly_budget_limit: number | null;
  updated_at: string;
}

export interface AIModelResponse {
  preferred_ai_model: string;
  available_models: string[];
  updated_at: string;
}

/**
 * Get user's technical level setting
 */
export async function getTechnicalLevel(): Promise<{ success: boolean; data?: TechnicalLevelResponse; error?: string }> {
  const cookieStore = await cookies();
  const token = cookieStore.get('auth_token')?.value;

  if (!token) {
    return { success: false, error: 'Not authenticated' };
  }

  try {
    const response = await fetch(`${API_URL}/settings/technical-level`, {
      headers: {
        'Authorization': `Bearer ${token}`,
      },
      cache: 'no-store',
    });

    if (response.ok) {
      const data = await response.json();
      return { success: true, data };
    } else if (response.status === 401) {
      cookieStore.delete('auth_token');
      return { success: false, error: 'Session expired' };
    } else {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to fetch settings' };
    }
  } catch (error) {
    return { success: false, error: 'Network error' };
  }
}

/**
 * Update user's technical level setting
 */
export async function updateTechnicalLevel(technicalLevel: 'technical' | 'non_technical'): Promise<{ success: boolean; data?: TechnicalLevelResponse; error?: string }> {
  const cookieStore = await cookies();
  const token = cookieStore.get('auth_token')?.value;

  if (!token) {
    return { success: false, error: 'Not authenticated' };
  }

  try {
    const response = await fetch(`${API_URL}/settings/technical-level`, {
      method: 'PUT',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ technical_level: technicalLevel }),
      cache: 'no-store',
    });

    if (response.ok) {
      const data = await response.json();
      return { success: true, data };
    } else if (response.status === 401) {
      cookieStore.delete('auth_token');
      return { success: false, error: 'Session expired' };
    } else {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to update settings' };
    }
  } catch (error) {
    return { success: false, error: 'Network error' };
  }
}

/**
 * Get user's region setting
 */
export async function getRegion(): Promise<{ success: boolean; data?: RegionResponse; error?: string }> {
  const cookieStore = await cookies();
  const token = cookieStore.get('auth_token')?.value;

  if (!token) {
    return { success: false, error: 'Not authenticated' };
  }

  try {
    const response = await fetch(`${API_URL}/settings/region`, {
      headers: { 'Authorization': `Bearer ${token}` },
      cache: 'no-store',
    });

    if (response.ok) {
      const data = await response.json();
      return { success: true, data };
    } else if (response.status === 401) {
      cookieStore.delete('auth_token');
      return { success: false, error: 'Session expired' };
    } else {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to fetch region' };
    }
  } catch (error) {
    return { success: false, error: 'Network error' };
  }
}

/**
 * Update user's region setting
 */
export async function updateRegion(defaultRegion: string, regionAutoDetect: boolean): Promise<{ success: boolean; data?: RegionResponse; error?: string }> {
  const cookieStore = await cookies();
  const token = cookieStore.get('auth_token')?.value;

  if (!token) {
    return { success: false, error: 'Not authenticated' };
  }

  try {
    const response = await fetch(`${API_URL}/settings/region`, {
      method: 'PUT',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ default_region: defaultRegion, region_auto_detect: regionAutoDetect }),
      cache: 'no-store',
    });

    if (response.ok) {
      const data = await response.json();
      return { success: true, data };
    } else if (response.status === 401) {
      cookieStore.delete('auth_token');
      return { success: false, error: 'Session expired' };
    } else {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to update region' };
    }
  } catch (error) {
    return { success: false, error: 'Network error' };
  }
}

/**
 * Get user's cost threshold setting
 */
export async function getCostThreshold(): Promise<{ success: boolean; data?: CostThresholdResponse; error?: string }> {
  const cookieStore = await cookies();
  const token = cookieStore.get('auth_token')?.value;

  if (!token) {
    return { success: false, error: 'Not authenticated' };
  }

  try {
    const response = await fetch(`${API_URL}/settings/cost-threshold`, {
      headers: { 'Authorization': `Bearer ${token}` },
      cache: 'no-store',
    });

    if (response.ok) {
      const data = await response.json();
      return { success: true, data };
    } else if (response.status === 401) {
      cookieStore.delete('auth_token');
      return { success: false, error: 'Session expired' };
    } else {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to fetch cost threshold' };
    }
  } catch (error) {
    return { success: false, error: 'Network error' };
  }
}

/**
 * Update user's cost threshold setting
 */
export async function updateCostThreshold(costThresholdAlert: number): Promise<{ success: boolean; data?: CostThresholdResponse; error?: string }> {
  const cookieStore = await cookies();
  const token = cookieStore.get('auth_token')?.value;

  if (!token) {
    return { success: false, error: 'Not authenticated' };
  }

  try {
    const response = await fetch(`${API_URL}/settings/cost-threshold`, {
      method: 'PUT',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ cost_threshold_alert: costThresholdAlert }),
      cache: 'no-store',
    });

    if (response.ok) {
      const data = await response.json();
      return { success: true, data };
    } else if (response.status === 401) {
      cookieStore.delete('auth_token');
      return { success: false, error: 'Session expired' };
    } else {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to update cost threshold' };
    }
  } catch (error) {
    return { success: false, error: 'Network error' };
  }
}

/**
 * Get user's monthly budget limit
 */
export async function getBudget(): Promise<{ success: boolean; data?: BudgetResponse; error?: string }> {
  const cookieStore = await cookies();
  const token = cookieStore.get('auth_token')?.value;

  if (!token) {
    return { success: false, error: 'Not authenticated' };
  }

  try {
    const response = await fetch(`${API_URL}/settings/budget`, {
      headers: { 'Authorization': `Bearer ${token}` },
      cache: 'no-store',
    });

    if (response.ok) {
      const data = await response.json();
      return { success: true, data };
    } else if (response.status === 401) {
      cookieStore.delete('auth_token');
      return { success: false, error: 'Session expired' };
    } else {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to fetch budget' };
    }
  } catch (error) {
    return { success: false, error: 'Network error' };
  }
}

/**
 * Update user's monthly budget limit
 */
export async function updateBudget(monthlyBudgetLimit: number | null): Promise<{ success: boolean; data?: BudgetResponse; error?: string }> {
  const cookieStore = await cookies();
  const token = cookieStore.get('auth_token')?.value;

  if (!token) {
    return { success: false, error: 'Not authenticated' };
  }

  try {
    const response = await fetch(`${API_URL}/settings/budget`, {
      method: 'PUT',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ monthly_budget_limit: monthlyBudgetLimit }),
      cache: 'no-store',
    });

    if (response.ok) {
      const data = await response.json();
      return { success: true, data };
    } else if (response.status === 401) {
      cookieStore.delete('auth_token');
      return { success: false, error: 'Session expired' };
    } else {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to update budget' };
    }
  } catch (error) {
    return { success: false, error: 'Network error' };
  }
}

/**
 * Get user's AI model setting
 */
export async function getAIModel(): Promise<{ success: boolean; data?: AIModelResponse; error?: string }> {
  const cookieStore = await cookies();
  const token = cookieStore.get('auth_token')?.value;

  if (!token) {
    return { success: false, error: 'Not authenticated' };
  }

  try {
    const response = await fetch(`${API_URL}/settings/ai-model`, {
      headers: { 'Authorization': `Bearer ${token}` },
      cache: 'no-store',
    });

    if (response.ok) {
      const data = await response.json();
      return { success: true, data };
    } else if (response.status === 401) {
      cookieStore.delete('auth_token');
      return { success: false, error: 'Session expired' };
    } else {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to fetch AI model' };
    }
  } catch (error) {
    return { success: false, error: 'Network error' };
  }
}

/**
 * Update user's AI model setting
 */
export async function updateAIModel(preferredAiModel: string): Promise<{ success: boolean; data?: AIModelResponse; error?: string }> {
  const cookieStore = await cookies();
  const token = cookieStore.get('auth_token')?.value;

  if (!token) {
    return { success: false, error: 'Not authenticated' };
  }

  try {
    const response = await fetch(`${API_URL}/settings/ai-model`, {
      method: 'PUT',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ preferred_ai_model: preferredAiModel }),
      cache: 'no-store',
    });

    if (response.ok) {
      const data = await response.json();
      return { success: true, data };
    } else if (response.status === 401) {
      cookieStore.delete('auth_token');
      return { success: false, error: 'Session expired' };
    } else {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to update AI model' };
    }
  } catch (error) {
    return { success: false, error: 'Network error' };
  }
}


/**
 * Get GitHub integration status
 */
export async function getGitHubIntegrationStatus(): Promise<{ connected: boolean; username?: string; tokenValid?: boolean }> {
  const cookieStore = await cookies();
  const token = cookieStore.get('auth_token')?.value;

  if (!token) {
    return { connected: false };
  }

  try {
    const response = await fetch(`${API_URL}/integrations/github/status`, {
      headers: {
        'Authorization': `Bearer ${token}`,
      },
      cache: 'no-store',
    });

    if (response.ok) {
      const data = await response.json();
      return { connected: data.connected, username: data.username, tokenValid: data.tokenValid };
    }
    
    return { connected: false };
  } catch (error) {
    return { connected: false };
  }
}

/**
 * Get GitHub repositories for the authenticated user
 */
export async function getGitHubRepositories(): Promise<{ repositories: any[]; tokenNeedsRefresh?: boolean; message?: string }> {
  const cookieStore = await cookies();
  const token = cookieStore.get('auth_token')?.value;

  if (!token) {
    return { repositories: [] };
  }

  try {
    const response = await fetch(`${API_URL}/integrations/github/repositories`, {
      headers: {
        'Authorization': `Bearer ${token}`,
      },
      cache: 'no-store',
    });

    if (response.ok) {
      const data = await response.json();
      return {
        repositories: data.repositories || [],
        tokenNeedsRefresh: data.token_needs_refresh,
        message: data.message,
      };
    }
    
    return { repositories: [] };
  } catch (error) {
    return { repositories: [] };
  }
}


/**
 * Update user profile information
 */
export async function updateProfile(formData: FormData): Promise<{ success: boolean; error?: string }> {
  const cookieStore = await cookies();
  const token = cookieStore.get('auth_token')?.value;

  if (!token) {
    return { success: false, error: 'Not authenticated' };
  }

  try {
    const response = await fetch(`${API_URL}/users/profile`, {
      method: 'PUT',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        fullName: formData.get('fullName'),
        phone: formData.get('phone'),
        company: formData.get('company'),
        jobTitle: formData.get('jobTitle'),
        location: formData.get('location'),
      }),
      cache: 'no-store',
    });

    if (response.ok) {
      return { success: true };
    } else if (response.status === 401) {
      cookieStore.delete('auth_token');
      return { success: false, error: 'Session expired' };
    } else {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to update profile' };
    }
  } catch (error) {
    return { success: false, error: 'Network error' };
  }
}

/**
 * Upload user avatar
 */
export async function uploadAvatar(formData: FormData): Promise<{ success: boolean; error?: string }> {
  const cookieStore = await cookies();
  const token = cookieStore.get('auth_token')?.value;

  if (!token) {
    return { success: false, error: 'Not authenticated' };
  }

  try {
    const response = await fetch(`${API_URL}/users/avatar`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${token}`,
      },
      body: formData,
      cache: 'no-store',
    });

    if (response.ok) {
      return { success: true };
    } else if (response.status === 401) {
      cookieStore.delete('auth_token');
      return { success: false, error: 'Session expired' };
    } else {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to upload avatar' };
    }
  } catch (error) {
    return { success: false, error: 'Network error' };
  }
}

/**
 * Change user password
 */
export async function changePassword(formData: FormData): Promise<{ success: boolean; error?: string }> {
  const cookieStore = await cookies();
  const token = cookieStore.get('auth_token')?.value;

  if (!token) {
    return { success: false, error: 'Not authenticated' };
  }

  const currentPassword = formData.get('currentPassword') as string;
  const newPassword = formData.get('newPassword') as string;
  const confirmPassword = formData.get('confirmPassword') as string;

  if (!currentPassword || !newPassword || !confirmPassword) {
    return { success: false, error: 'All fields are required' };
  }

  if (newPassword !== confirmPassword) {
    return { success: false, error: 'New passwords do not match' };
  }

  if (newPassword.length < 8) {
    return { success: false, error: 'Password must be at least 8 characters' };
  }

  try {
    const response = await fetch(`${API_URL}/users/password`, {
      method: 'PUT',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        currentPassword,
        newPassword,
      }),
      cache: 'no-store',
    });

    if (response.ok) {
      return { success: true };
    } else if (response.status === 401) {
      cookieStore.delete('auth_token');
      return { success: false, error: 'Session expired' };
    } else {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to change password' };
    }
  } catch (error) {
    return { success: false, error: 'Network error' };
  }
}


/**
 * Connect GitHub account
 */
export async function connectGitHub(): Promise<{ success: boolean; url?: string; error?: string }> {
  const cookieStore = await cookies();
  const token = cookieStore.get('auth_token')?.value;

  if (!token) {
    return { success: false, error: 'Not authenticated' };
  }

  try {
    const response = await fetch(`${API_URL}/integrations/github/connect`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${token}`,
      },
      cache: 'no-store',
    });

    if (response.ok) {
      const data = await response.json();
      return { success: true, url: data.url };
    } else if (response.status === 401) {
      cookieStore.delete('auth_token');
      return { success: false, error: 'Session expired' };
    } else {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to connect GitHub' };
    }
  } catch (error) {
    return { success: false, error: 'Network error' };
  }
}

/**
 * Disconnect GitHub account
 */
export async function disconnectGitHub(): Promise<{ success: boolean; error?: string }> {
  const cookieStore = await cookies();
  const token = cookieStore.get('auth_token')?.value;

  if (!token) {
    return { success: false, error: 'Not authenticated' };
  }

  try {
    const response = await fetch(`${API_URL}/integrations/github/disconnect`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${token}`,
      },
      cache: 'no-store',
    });

    if (response.ok) {
      return { success: true };
    } else if (response.status === 401) {
      cookieStore.delete('auth_token');
      return { success: false, error: 'Session expired' };
    } else {
      const errorData = await response.json().catch(() => ({}));
      return { success: false, error: errorData.detail || 'Failed to disconnect GitHub' };
    }
  } catch (error) {
    return { success: false, error: 'Network error' };
  }
}
