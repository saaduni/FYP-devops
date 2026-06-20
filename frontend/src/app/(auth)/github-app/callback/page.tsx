'use client';

import { Suspense, useEffect, useState, useRef } from 'react';
import { useSearchParams, useRouter } from 'next/navigation';
import { Loader2, AlertCircle, CheckCircle, Github } from 'lucide-react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { loginWithGitHubApp } from '@/lib/actions/auth';

type CallbackStatus = 'loading' | 'success' | 'error';

/**
 * Loading fallback for Suspense boundary
 */
function CallbackLoading() {
  return (
    <Card padding="lg">
      <CardHeader className="text-center">
        <CardTitle className="text-2xl">Setting up your account...</CardTitle>
        <CardDescription>
          Please wait while we configure your GitHub integration
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col items-center gap-4">
        <Loader2 className="h-12 w-12 animate-spin text-[var(--text-secondary)]" />
      </CardContent>
    </Card>
  );
}

/**
 * GitHub App callback content
 * Handles the redirect from GitHub after app installation
 */
function GitHubAppCallbackContent() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const [status, setStatus] = useState<CallbackStatus>('loading');
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState('Setting up your account...');
  // Guard against double-execution (React StrictMode + useEffect)
  const hasProcessedRef = useRef(false);

  useEffect(() => {
    // Prevent double execution
    if (hasProcessedRef.current) return;

    const handleCallback = async () => {
      const installationId = searchParams.get('installation_id');
      const setupAction = searchParams.get('setup_action');

      if (!installationId) {
        setStatus('error');
        setError('No installation ID received from GitHub. Please try again.');
        return;
      }

      // Mark as processing to prevent double-send
      hasProcessedRef.current = true;

      try {
        setMessage('Verifying your GitHub installation...');

        const result = await loginWithGitHubApp(
          installationId,
          setupAction || 'install',
        );

        if (result.success) {
          setStatus('success');
          setMessage(
            result.isNewUser
              ? 'Account created successfully!'
              : 'Welcome back!',
          );

          // Use window.location for a full page navigation to ensure cookies
          // are picked up by the middleware and auth context on the fresh load
          setTimeout(() => {
            window.location.href = '/dashboard';
          }, 1000);
        } else {
          hasProcessedRef.current = false;
          setStatus('error');
          setError(result.error || 'Failed to authenticate with GitHub');
        }
      } catch (err) {
        console.error('GitHub App callback error:', err);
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
        <div className="flex justify-center mb-4">
          <div className="flex h-16 w-16 items-center justify-center rounded-full bg-[var(--background-tertiary)]">
            <Github className="h-8 w-8" />
          </div>
        </div>
        <CardTitle className="text-2xl">
          {status === 'loading' && 'Setting up...'}
          {status === 'success' && 'All set!'}
          {status === 'error' && 'Something went wrong'}
        </CardTitle>
        <CardDescription>
          {status === 'loading' && message}
          {status === 'success' && 'Redirecting you to the dashboard'}
          {status === 'error' && 'There was a problem setting up your account'}
        </CardDescription>
      </CardHeader>

      <CardContent className="flex flex-col items-center gap-4">
        {status === 'loading' && (
          <div className="flex flex-col items-center gap-3">
            <Loader2 className="h-12 w-12 animate-spin text-[var(--text-secondary)]" />
            <p className="text-sm text-[var(--text-tertiary)]">{message}</p>
          </div>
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
                  setMessage('Redirecting to GitHub...');
                  // Redirect to GitHub App installation
                  const apiUrl =
                    process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
                  fetch(`${apiUrl}/api/auth/github-app/authorize`)
                    .then((r) => r.json())
                    .then((data) => {
                      window.location.href = data.url;
                    })
                    .catch(() => {
                      setStatus('error');
                      setError('Failed to redirect to GitHub');
                    });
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
 * GitHub App installation callback page
 * Handles the redirect from GitHub after a user installs the app
 * 
 * URL: /auth/github-app/callback?installation_id=123&setup_action=install
 */
export default function GitHubAppCallbackPage() {
  return (
    <Suspense fallback={<CallbackLoading />}>
      <GitHubAppCallbackContent />
    </Suspense>
  );
}
