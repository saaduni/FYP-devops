'use client';

import { Suspense, useEffect, useState, useRef } from 'react';
import { useSearchParams, useRouter } from 'next/navigation';
import { Loader2, AlertCircle, CheckCircle } from 'lucide-react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { loginWithGitHub } from '@/lib/actions/auth';

type CallbackStatus = 'loading' | 'success' | 'error';

/**
 * Loading fallback for Suspense boundary
 */
function CallbackLoading() {
  return (
    <Card padding="lg">
      <CardHeader className="text-center">
        <CardTitle className="text-2xl">Authenticating...</CardTitle>
        <CardDescription>
          Please wait while we complete your GitHub sign-in
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col items-center gap-4">
        <Loader2 className="h-12 w-12 animate-spin text-[var(--text-secondary)]" />
      </CardContent>
    </Card>
  );
}

/**
 * GitHub OAuth callback content component
 * Uses useSearchParams which requires Suspense boundary
 */
function GitHubCallbackContent() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const [status, setStatus] = useState<CallbackStatus>('loading');
  const [error, setError] = useState<string | null>(null);
  // Guard against double-execution (React StrictMode + useEffect)
  const hasProcessedRef = useRef(false);

  useEffect(() => {
    // Prevent double execution
    if (hasProcessedRef.current) return;

    const handleCallback = async () => {
      const code = searchParams.get('code');
      const errorParam = searchParams.get('error');
      const errorDescription = searchParams.get('error_description');

      // Handle OAuth error from GitHub
      if (errorParam) {
        setStatus('error');
        setError(errorDescription || 'GitHub authentication was cancelled or failed');
        return;
      }

      // Validate code parameter
      if (!code) {
        setStatus('error');
        setError('No authorization code received from GitHub');
        return;
      }

      // Mark as processing to prevent double-send
      hasProcessedRef.current = true;

      try {
        // Exchange code for token via Server Action
        const result = await loginWithGitHub(code);

        if (result.success) {
          setStatus('success');
          // Use window.location for a full page navigation to ensure cookies
          // are picked up by the middleware and auth context on the fresh load
          setTimeout(() => {
            window.location.href = '/dashboard';
          }, 1000);
        } else {
          // Allow retry on failure
          hasProcessedRef.current = false;
          setStatus('error');
          setError(result.error || 'Failed to authenticate with GitHub');
        }
      } catch (err) {
        hasProcessedRef.current = false;
        setStatus('error');
        setError('An unexpected error occurred during authentication');
      }
    };

    handleCallback();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);  // Run only once on mount

  return (
    <Card padding="lg">
      <CardHeader className="text-center">
        <CardTitle className="text-2xl">
          {status === 'loading' && 'Authenticating...'}
          {status === 'success' && 'Success!'}
          {status === 'error' && 'Authentication Failed'}
        </CardTitle>
        <CardDescription>
          {status === 'loading' && 'Please wait while we complete your GitHub sign-in'}
          {status === 'success' && 'Redirecting you to the dashboard'}
          {status === 'error' && 'There was a problem signing you in'}
        </CardDescription>
      </CardHeader>

      <CardContent className="flex flex-col items-center gap-4">
        {status === 'loading' && (
          <Loader2 className="h-12 w-12 animate-spin text-[var(--text-secondary)]" />
        )}

        {status === 'success' && (
          <div className="flex flex-col items-center gap-2">
            <CheckCircle className="h-12 w-12 text-[var(--status-success)]" />
            <p className="text-sm text-[var(--text-secondary)]">
              You&apos;ll be redirected automatically...
            </p>
          </div>
        )}

        {status === 'error' && (
          <div className="flex flex-col items-center gap-4">
            <AlertCircle className="h-12 w-12 text-[var(--status-error)]" />
            
            {error && (
              <div 
                className="p-3 rounded-md bg-[var(--status-error)]/10 border border-[var(--status-error)]/20 text-[var(--status-error)] text-sm text-center max-w-sm"
                role="alert"
              >
                {error}
              </div>
            )}

            <div className="flex gap-3">
              <Button
                variant="secondary"
                onClick={() => router.push('/login')}
              >
                Back to Login
              </Button>
              <Button
                onClick={() => {
                  setStatus('loading');
                  setError(null);
                  // Retry by redirecting to GitHub auth
                  window.location.href = `${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/auth/github/authorize`;
                }}
              >
                Try Again
              </Button>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

/**
 * GitHub OAuth callback page
 * Handles the OAuth callback with code parameter
 * Exchanges code for token via Server Action
 * Requirements: 1.2
 */
export default function GitHubCallbackPage() {
  return (
    <Suspense fallback={<CallbackLoading />}>
      <GitHubCallbackContent />
    </Suspense>
  );
}
