'use server';

import { cookies } from 'next/headers';
import { redirect } from 'next/navigation';

const API_URL = process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

export interface ActionResult {
  success: boolean;
  error?: string;
}

/**
 * Login with email and password
 * Sets auth_token cookie on success and redirects to dashboard
 */
export async function login(formData: FormData): Promise<ActionResult> {
  const email = formData.get('email') as string;
  const password = formData.get('password') as string;

  if (!email || !password) {
    return { success: false, error: 'Email and password are required' };
  }

  try {
    const response = await fetch(`${API_URL}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.message || 'Invalid credentials'
      };
    }

    const { token } = await response.json();

    const cookieStore = await cookies();
    cookieStore.set('auth_token', token, {
      httpOnly: true,
      secure: process.env.NODE_ENV === 'production',
      sameSite: 'lax',
      maxAge: 60 * 60 * 24 * 7, // 7 days
      path: '/',
    });
  } catch (error) {
    return {
      success: false,
      error: 'An error occurred during login. Please try again.'
    };
  }

  redirect('/dashboard');
}

/**
 * Login with GitHub OAuth code
 * Exchanges code for token and sets auth_token cookie
 */
export async function loginWithGitHub(code: string): Promise<ActionResult> {
  if (!code) {
    return { success: false, error: 'GitHub authorization code is required' };
  }

  try {
    const response = await fetch(`${API_URL}/auth/github/callback`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include', // Important: Include cookies in request/response
      body: JSON.stringify({ code }),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.detail || errorData.message || 'GitHub authentication failed'
      };
    }

    const data = await response.json();

    // Backend already set the cookie, but we also set it on frontend for redundancy
    if (data.token) {
      const cookieStore = await cookies();
      cookieStore.set('auth_token', data.token, {
        httpOnly: true,
        secure: process.env.NODE_ENV === 'production',
        sameSite: 'lax',
        maxAge: 60 * 60 * 24 * 7, // 7 days
        path: '/',
      });
    }

    return { success: true };
  } catch (error) {
    console.error('GitHub login error:', error);
    return {
      success: false,
      error: 'An error occurred during GitHub login. Please try again.'
    };
  }
}

/**
 * Register a new user account
 */
export async function register(formData: FormData): Promise<ActionResult> {
  const username = formData.get('username') as string;
  const email = formData.get('email') as string;
  const password = formData.get('password') as string;
  const fullName = formData.get('fullName') as string | null;

  if (!username || !email || !password) {
    return { success: false, error: 'Username, email, and password are required' };
  }

  // Validate username format
  if (!/^[a-zA-Z0-9_-]{3,50}$/.test(username)) {
    return {
      success: false,
      error: 'Username must be 3-50 characters and contain only letters, numbers, underscores, and hyphens'
    };
  }

  // Validate password strength
  if (password.length < 8) {
    return { success: false, error: 'Password must be at least 8 characters' };
  }

  try {
    const response = await fetch(`${API_URL}/auth/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        username,
        email,
        password,
        fullName: fullName || undefined,
      }),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.message || 'Registration failed'
      };
    }

    return { success: true };
  } catch (error) {
    return {
      success: false,
      error: 'An error occurred during registration. Please try again.'
    };
  }
}

/**
 * Logout the current user
 * Clears auth_token cookie and redirects to login
 */
export async function logout(): Promise<void> {
  const cookieStore = await cookies();
  const token = cookieStore.get('auth_token')?.value;

  // Optionally notify the backend about logout
  if (token) {
    try {
      await fetch(`${API_URL}/auth/logout`, {
        method: 'POST',
        headers: { 'Authorization': `Bearer ${token}` },
      });
    } catch {
      // Ignore errors during logout notification
    }
  }

  cookieStore.delete('auth_token');
  redirect('/login');
}

/**
 * Get the current authentication token
 * Used internally by other server actions
 */
export async function getAuthToken(): Promise<string | undefined> {
  const cookieStore = await cookies();
  return cookieStore.get('auth_token')?.value;
}

/**
 * Get the current authenticated user
 * Reads the auth_token cookie server-side and fetches from backend
 * This avoids cross-origin cookie issues (frontend on :3000, backend on :8000)
 */
export async function getCurrentUser(): Promise<{ success: boolean; user?: any; error?: string }> {
  try {
    // Await cookies() separately to handle potential race conditions
    const cookieStore = await cookies();
    const token = cookieStore.get('auth_token')?.value;

    if (!token) {
      // Not an error - user is simply not authenticated
      return { success: false, error: 'Not authenticated' };
    }

    // Add timeout to prevent hanging requests
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 3000); // Keep auth fast even if backend is struggling

    try {
      const response = await fetch(`${API_URL}/auth/me`, {
        method: 'GET',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
        cache: 'no-store',
        signal: controller.signal,
        // Ensure fresh data on every request
        next: { revalidate: 0 },
      });

      clearTimeout(timeoutId);

      if (response.ok) {
        const user = await response.json();
        return { success: true, user };
      } else if (response.status === 401) {
        // Token is invalid/expired — clear the cookie
        try {
          cookieStore.delete('auth_token');
        } catch (deleteError) {
          console.error('[Auth] Failed to delete expired cookie:', deleteError);
        }
        return { success: false, error: 'Session expired' };
      } else {
        const errorText = await response.text().catch(() => 'Unknown error');
        console.error(`[Auth] Failed to fetch user: ${response.status} - ${errorText}`);
        return { success: false, error: 'Failed to fetch user' };
      }
    } catch (fetchError) {
      clearTimeout(timeoutId);
      
      if (fetchError instanceof Error && fetchError.name === 'AbortError') {
        return { success: false, error: 'Request timed out' };
      }
      
      console.error('[Auth] Network error fetching user:', fetchError);
      return { success: false, error: 'Network error' };
    }
  } catch (cookieError) {
    // This can happen during initial SSR or when cookies() fails
    console.error('[Auth] Error reading cookies:', cookieError);
    return { success: false, error: 'Failed to read authentication state' };
  }
}

/**
 * Get GitHub App installation URL (Vercel-style flow)
 * Returns the URL to redirect users to for GitHub App installation
 */
export async function getGitHubAppAuthUrl(): Promise<{ url: string } | null> {
  try {
    const response = await fetch(`${API_URL}/auth/github-app/authorize`);
    if (!response.ok) return null;
    return await response.json();
  } catch {
    return null;
  }
}

/**
 * Login with GitHub App installation
 * Exchanges installation_id for auth token (Vercel-style)
 */
export async function loginWithGitHubApp(
  installationId: string,
  setupAction?: string,
): Promise<ActionResult & { isNewUser?: boolean }> {
  if (!installationId) {
    return { success: false, error: 'Installation ID is required' };
  }

  try {
    const response = await fetch(`${API_URL}/auth/github-app/callback`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include',
      body: JSON.stringify({
        installation_id: installationId,
        setup_action: setupAction || 'install',
      }),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.detail || errorData.message || 'GitHub App authentication failed',
      };
    }

    const data = await response.json();

    if (data.token) {
      const cookieStore = await cookies();
      cookieStore.set('auth_token', data.token, {
        httpOnly: true,
        secure: process.env.NODE_ENV === 'production',
        sameSite: 'lax',
        maxAge: 60 * 60 * 24 * 7,
        path: '/',
      });
    }

    return {
      success: true,
      isNewUser: data.is_new_user,
    };
  } catch (error) {
    console.error('GitHub App login error:', error);
    return {
      success: false,
      error: 'An error occurred during GitHub App login. Please try again.',
    };
  }
}
