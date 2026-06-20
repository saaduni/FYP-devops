'use client';

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from 'react';
import type { User } from '@/types/user';
import { logout as logoutAction } from '@/lib/actions/auth';

interface AuthState {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  error: string | null;
}

interface AuthContextValue extends AuthState {
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  clearError: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);
const DEV_MODE = process.env.NEXT_PUBLIC_DEV_MODE === 'true';

const MOCK_USER: User = {
  uid: 'dev-user-1',
  username: 'devuser',
  email: 'dev@example.com',
  fullName: 'Dev User',
  role: 'developer',
  status: 'active',
  authProvider: 'email',
  tenantId: 'dev-tenant-1',
  createdAt: new Date().toISOString(),
};

const ADMIN_USER: User = {
  uid: 'admin-user-1',
  username: 'admin',
  email: 'admin@gmail.com',
  fullName: 'Admin User',
  role: 'admin',
  status: 'active',
  authProvider: 'email',
  tenantId: 'admin-tenant-1',
  createdAt: new Date().toISOString(),
};

const getMockUser = (): User => {
  if (typeof window !== 'undefined') {
    const storedEmail = localStorage.getItem('dev_user_email');
    if (storedEmail === 'admin@gmail.com') {
      return ADMIN_USER;
    }
  }
  return MOCK_USER;
};

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<AuthState>({
    user: null,
    isAuthenticated: false,
    isLoading: true,
    error: null,
  });
  const inFlightRef = useRef<Promise<void> | null>(null);

  const fetchUser = useCallback(async () => {
    if (DEV_MODE) {
      setState({
        user: getMockUser(),
        isAuthenticated: true,
        isLoading: false,
        error: null,
      });
      return;
    }

    if (inFlightRef.current) {
      return inFlightRef.current;
    }

    const request = (async () => {
      try {
        setState((prev) => ({ ...prev, isLoading: true, error: null }));

        const response = await fetch('/api/auth/me', {
          method: 'GET',
          cache: 'no-store',
          credentials: 'same-origin',
        });
        const payload = await response.json().catch(() => ({}));

        if (response.ok) {
          setState({
            user: payload as User,
            isAuthenticated: true,
            isLoading: false,
            error: null,
          });
          return;
        }

        if (response.status === 401) {
          setState({
            user: null,
            isAuthenticated: false,
            isLoading: false,
            error: null,
          });
          return;
        }

        setState({
          user: null,
          isAuthenticated: false,
          isLoading: false,
          error: typeof payload?.error === 'string' ? payload.error : 'Unable to verify authentication',
        });
      } catch (error) {
        setState({
          user: null,
          isAuthenticated: false,
          isLoading: false,
          error: error instanceof Error ? error.message : 'Unable to load authentication state',
        });
      } finally {
        inFlightRef.current = null;
      }
    })();

    inFlightRef.current = request;
    return request;
  }, []);

  const logout = useCallback(async () => {
    try {
      setState((prev) => ({ ...prev, isLoading: true }));

      if (typeof window !== 'undefined') {
        localStorage.removeItem('dev_user_email');
      }

      await logoutAction();
    } catch {
      setState({
        user: null,
        isAuthenticated: false,
        isLoading: false,
        error: null,
      });
    }
  }, []);

  const refreshUser = useCallback(async () => {
    await fetchUser();
  }, [fetchUser]);

  const clearError = useCallback(() => {
    setState((prev) => ({ ...prev, error: null }));
  }, []);

  useEffect(() => {
    fetchUser();
  }, [fetchUser]);

  const value: AuthContextValue = {
    ...state,
    logout,
    refreshUser,
    clearError,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}

export { AuthContext };
