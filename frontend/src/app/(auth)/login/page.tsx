'use client';

import { Suspense, useActionState } from 'react';
import Link from 'next/link';
import Image from 'next/image';
import { useSearchParams } from 'next/navigation';
import { Github, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '@/components/ui/card';
import { login } from '@/lib/actions/auth';

interface LoginState {
  error?: string;
}

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
const DEV_MODE = process.env.NEXT_PUBLIC_DEV_MODE === 'true';

/**
 * Loading fallback for Suspense boundary
 */
function LoginLoading() {
  return (
    <Card padding="lg">
      <CardHeader className="text-center">
        <CardTitle className="text-2xl">Welcome back</CardTitle>
        <CardDescription>
          Sign in to your account to continue
        </CardDescription>
      </CardHeader>
      <CardContent className="flex justify-center py-8">
        <Loader2 className="h-8 w-8 animate-spin text-[var(--text-secondary)]" />
      </CardContent>
    </Card>
  );
}

/**
 * Login form content component
 * Uses useSearchParams which requires Suspense boundary
 */
function LoginContent() {
  const searchParams = useSearchParams();
  const redirect = searchParams.get('redirect');

  // Use useActionState for form state management
  const [state, formAction, isPending] = useActionState<LoginState, FormData>(
    async (_prevState, formData) => {
      const email = formData.get('email') as string;
      const password = formData.get('password') as string;
      
      // Dev mode - store email and redirect
      if (DEV_MODE) {
        // Check for admin credentials
        if (email === 'admin@gmail.com' && password === 'admin') {
          localStorage.setItem('dev_user_email', 'admin@gmail.com');
          window.location.href = '/dashboard';
          return {};
        }
        // Any other credentials work as regular user
        localStorage.setItem('dev_user_email', email);
        window.location.href = '/dashboard';
        return {};
      }
      
      const result = await login(formData);
      if (!result.success && result.error) {
        return { error: result.error };
      }
      return {};
    },
    {}
  );

  /**
   * Handle GitHub login — uses GitHub App flow (Vercel-style)
   * Falls back to OAuth if GitHub App is not configured
   */
  const handleGitHubLogin = async () => {
    try {
      // Use OAuth flow (works for both new and returning users)
      // The OAuth client_id is the GitHub App's client_id, so permissions
      // come from the App settings. After login, we look up installation_id.
      const response = await fetch(`${API_URL}/auth/github/authorize`);
      if (response.ok) {
        const { url } = await response.json();
        window.location.href = url;
        return;
      }
      
      // Fall back to GitHub App installation flow (first-time only)
      const appResponse = await fetch(`${API_URL}/auth/github-app/authorize`);
      if (appResponse.ok) {
        const { url } = await appResponse.json();
        window.location.href = url;
      }
    } catch (error) {
      console.error('Failed to initiate GitHub login:', error);
    }
  };

  return (
    <Card padding="lg">
      <CardHeader className="text-center">
        <Link href="/" className="flex items-center justify-center gap-2 mb-4">
          <Image
            src="/logo.png"
            alt="InfroAI Logo"
            width={40}
            height={40}
            className="rounded-lg"
          />
          <span className="text-2xl font-bold text-[var(--text-primary)]">InfroAI</span>
        </Link>
        <CardTitle className="text-2xl">Welcome back</CardTitle>
        <CardDescription>
          Sign in to your account to continue
        </CardDescription>
      </CardHeader>

      <CardContent>
        <form action={formAction} className="space-y-4">
          {/* Hidden redirect field */}
          {redirect && (
            <input type="hidden" name="redirect" value={redirect} />
          )}

          {/* Error message */}
          {state.error && (
            <div 
              className="p-3 rounded-md bg-[var(--status-error)]/10 border border-[var(--status-error)]/20 text-[var(--status-error)] text-sm"
              role="alert"
            >
              {state.error}
            </div>
          )}

          <Input
            label="Email"
            name="email"
            type="email"
            placeholder="you@example.com"
            required
            autoComplete="email"
            disabled={isPending}
          />

          <Input
            label="Password"
            name="password"
            type="password"
            placeholder="••••••••"
            required
            autoComplete="current-password"
            disabled={isPending}
          />

          <div className="flex items-center justify-end">
            <Link
              href="/forgot-password"
              className="text-sm text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors"
            >
              Forgot password?
            </Link>
          </div>

          <Button
            type="submit"
            className="w-full auth-submit-btn"
            loading={isPending}
            disabled={isPending}
          >
            Sign in
          </Button>
        </form>

        <div className="relative my-6">
          <div className="absolute inset-0 flex items-center">
            <span className="w-full border-t border-[var(--border-default)]" />
          </div>
          <div className="relative flex justify-center text-xs uppercase">
            <span className="bg-[var(--background-secondary)] px-2 text-[var(--text-tertiary)]">
              Or continue with
            </span>
          </div>
        </div>

        <Button
          type="button"
          variant="secondary"
          className="w-full"
          onClick={handleGitHubLogin}
          disabled={isPending}
        >
          <Github className="mr-2 h-4 w-4" />
          Continue with GitHub
        </Button>
      </CardContent>

      <CardFooter className="justify-center">
        <p className="text-sm text-[var(--text-secondary)]">
          Don&apos;t have an account?{' '}
          <Link
            href="/register"
            className="text-[var(--text-primary)] hover:underline font-medium"
          >
            Sign up
          </Link>
        </p>
      </CardFooter>
    </Card>
  );
}

/**
 * Login page component
 * Implements email/password form with Server Action
 * Requirements: 1.1, 1.2, 1.3
 */
export default function LoginPage() {
  return (
    <Suspense fallback={<LoginLoading />}>
      <LoginContent />
    </Suspense>
  );
}
