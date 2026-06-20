'use client';

import { Suspense, useEffect, useState, useRef } from 'react';
import { useSearchParams, useRouter } from 'next/navigation';
import { Loader2, AlertCircle, CheckCircle } from 'lucide-react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';

type CallbackStatus = 'loading' | 'success' | 'error';

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

/**
 * Loading fallback for Suspense boundary
 */
function CallbackLoading() {
  return (
    <Card padding="lg">
      <CardHeader className="text-center">
        <CardTitle className="text-2xl">Connecting GitHub...</CardTitle>
        <CardDescription>
          Please wait while we connect your GitHub account
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col items-center gap-4">
        <Loader2 className="h-12 w-12 animate-spin text-[var(--text-secondary)]" />
      </CardContent>
    </Card>
  );
}

/**
 * GitHub integration callback content component
 */
function GitHubIntegrationCallbackContent() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const [status, setStatus] = useState<CallbackStatus>('loading');
  const [error, setError] = useState<string | null>(null);
  const hasProcessedRef = useRef(false);

  useEffect(() => {
    if (hasProcessedRef.current) return;

    const handleCallback = async () => {
      const code = searchParams.get('code');
      const errorParam = searchParams.get('error');
      const errorDescription = searchParams.get('error_description');

      // Handle OAuth error from GitHub
      if (errorParam) {
        setStatus('error');
        setError(errorDescription || 'GitHub connection was cancelled or failed');
        return;
      }

      // Validate code parameter
      if (!code) {
        setStatus('error');
        setError('No authorization code received from GitHub');
        return;
      }

      hasProcessedRef.current = true;

      try {
        // Exchange code for connection via backend
        const response = await fetch(`${API_URL}/integrations/github/connect`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          credentials: 'include', // Include cookies for auth
          body: JSON.stringify({ code }),
        });

        if (response.ok) {
          setStatus('success');
          // Redirect to integrations page after short delay
          setTimeout(() => {
            window.location.href = '/settings/integrations';
          }, 1000);
        } else {
          hasProcessedRef.current = false;
          const errorData = await response.json().catch(() => ({}));
          setStatus('error');
          setError(errorData.detail || errorData.message || 'Failed to connect GitHub');
        }
      } catch (err) {
        hasProcessedRef.current = false;
        setStatus('error');
        setError('An unexpected error occurred while connecting GitHub');
      }
    };

    handleCallback();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="container max-w-md mx-auto py-12">
      <Card padding="lg">
        <CardHeader className="text-center">
          <CardTitle className="text-2xl">
            {status === 'loading' && 'Connecting GitHub...'}
            {status === 'success' && 'Success!'}
            {status === 'error' && 'Connection Failed'}
          </CardTitle>
          <CardDescription>
            {status === 'loading' && 'Please wait while we connect your GitHub account'}
            {status === 'success' && 'Redirecting you back to settings'}
            {status === 'error' && 'There was a problem connecting your GitHub account'}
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
                  onClick={() => router.push('/settings/integrations')}
                >
                  Back to Settings
                </Button>
                <Button
                  onClick={() => {
                    setStatus('loading');
                    setError(null);
                    // Retry by redirecting to GitHub auth
                    window.location.href = `${API_URL}/integrations/github/auth-url`;
                  }}
                >
                  Try Again
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

/**
 * GitHub integration OAuth callback page
 * Handles the OAuth callback for connecting GitHub to existing account
 */
export default function GitHubIntegrationCallbackPage() {
  return (
    <Suspense fallback={<CallbackLoading />}>
      <GitHubIntegrationCallbackContent />
    </Suspense>
  );
}
