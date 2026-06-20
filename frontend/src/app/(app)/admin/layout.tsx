'use client';

import React, { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/contexts/AuthContext';
import { useRBAC } from '@/hooks/useRBAC';

/**
 * Admin Layout Component
 * Protects admin routes by checking user role
 * Redirects non-admins to dashboard
 * Requirements: 12.5
 */
export default function AdminLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const router = useRouter();
  const { isAuthenticated, isLoading } = useAuth();
  const { canAccessAdmin, isAdmin } = useRBAC();

  useEffect(() => {
    // Wait for auth to load
    if (isLoading) return;

    // If not authenticated, middleware will handle redirect to login
    if (!isAuthenticated) return;

    // If authenticated but not admin, redirect to dashboard
    if (!canAccessAdmin) {
      router.replace('/dashboard');
    }
  }, [isAuthenticated, isLoading, canAccessAdmin, router]);

  // Show loading state while checking auth
  if (isLoading) {
    return (
      <div className="flex items-center justify-center min-h-[400px]">
        <div className="flex flex-col items-center gap-4">
          <div className="h-8 w-8 animate-spin rounded-full border-2 border-foreground-tertiary border-t-accent-blue" />
          <p className="text-sm text-foreground-secondary">Loading...</p>
        </div>
      </div>
    );
  }

  // Don't render children if not admin
  if (!isAdmin) {
    return (
      <div className="flex items-center justify-center min-h-[400px]">
        <div className="flex flex-col items-center gap-4">
          <p className="text-sm text-foreground-secondary">Redirecting...</p>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
