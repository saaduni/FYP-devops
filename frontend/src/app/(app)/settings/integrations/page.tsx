'use client';

import React, { useState, useEffect } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { 
  connectGitHub, 
  disconnectGitHub, 
  getGitHubIntegrationStatus 
} from '@/lib/actions/settings';
import { 
  Github, 
  Check, 
  X, 
  ExternalLink, 
  AlertCircle,
  Shield,
  GitBranch,
  Users,
  Mail,
  BookOpen
} from 'lucide-react';

interface GitHubStatus {
  connected: boolean;
  username?: string;
  avatarUrl?: string;
  permissions?: string[];
  connectedAt?: string;
}

/**
 * Permission descriptions for GitHub OAuth scopes
 */
const permissionDescriptions: Record<string, { icon: React.ReactNode; description: string }> = {
  'repo': {
    icon: <BookOpen className="h-4 w-4" />,
    description: 'Full control of private repositories',
  },
  'read:user': {
    icon: <Users className="h-4 w-4" />,
    description: 'Read access to profile data',
  },
  'user:email': {
    icon: <Mail className="h-4 w-4" />,
    description: 'Access to email addresses',
  },
  'read:org': {
    icon: <Users className="h-4 w-4" />,
    description: 'Read access to organization membership',
  },
  'workflow': {
    icon: <GitBranch className="h-4 w-4" />,
    description: 'Update GitHub Action workflows',
  },
};

/**
 * Integrations Settings Page
 * Displays GitHub integration status and allows connect/disconnect
 * Requirements: 11.3, 11.4, 11.5
 */
export default function IntegrationsSettingsPage() {
  const [githubStatus, setGithubStatus] = useState<GitHubStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showDisconnectConfirm, setShowDisconnectConfirm] = useState(false);

  /**
   * Fetch GitHub integration status on mount and when refresh param changes
   */
  useEffect(() => {
    async function fetchStatus() {
      setLoading(true);
      try {
        const status = await getGitHubIntegrationStatus();
        console.log('GitHub status:', status);
        setGithubStatus(status);
      } catch (err) {
        console.error('Failed to load GitHub status:', err);
        setError('Failed to load integration status');
      } finally {
        setLoading(false);
      }
    }
    fetchStatus();
  }, []); // Will refetch when component remounts

  /**
   * Handle GitHub connect button click
   */
  const handleConnect = async () => {
    setActionLoading(true);
    setError(null);

    const result = await connectGitHub();

    if (result.success && result.url) {
      // Redirect to GitHub OAuth
      window.location.href = result.url;
    } else {
      setError(result.error || 'Failed to connect GitHub');
      setActionLoading(false);
    }
  };

  /**
   * Handle GitHub disconnect confirmation
   */
  const handleDisconnect = async () => {
    setActionLoading(true);
    setError(null);

    const result = await disconnectGitHub();

    setActionLoading(false);
    setShowDisconnectConfirm(false);

    if (result.success) {
      setGithubStatus({ connected: false });
    } else {
      setError(result.error || 'Failed to disconnect GitHub');
    }
  };

  /**
   * Format date for display
   */
  const formatDate = (dateString: string) => {
    return new Date(dateString).toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'long',
      day: 'numeric',
    });
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-12">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-[var(--text-primary)]" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* GitHub Integration Card */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[var(--background-tertiary)]">
                <Github className="h-5 w-5" />
              </div>
              <div>
                <CardTitle>GitHub</CardTitle>
                <CardDescription>
                  Connect your GitHub account to deploy from repositories
                </CardDescription>
              </div>
            </div>
            <Badge variant={githubStatus?.connected ? 'success' : 'neutral'}>
              {githubStatus?.connected ? 'Connected' : 'Not Connected'}
            </Badge>
          </div>
        </CardHeader>
        <CardContent>
          {error && (
            <div className="mb-4 flex items-center gap-2 rounded-lg bg-[var(--status-error)]/10 px-4 py-3 text-sm text-[var(--status-error)]">
              <AlertCircle className="h-4 w-4" />
              {error}
            </div>
          )}

          {githubStatus?.connected ? (
            <div className="space-y-6">
              {/* Connected Account Info */}
              <div className="flex items-center gap-4 rounded-lg bg-[var(--background-tertiary)] p-4">
                <div className="h-12 w-12 rounded-full overflow-hidden bg-[var(--background-secondary)]">
                  {githubStatus.avatarUrl ? (
                    <img
                      src={githubStatus.avatarUrl}
                      alt={githubStatus.username}
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    <div className="h-full w-full flex items-center justify-center">
                      <Github className="h-6 w-6 text-[var(--text-tertiary)]" />
                    </div>
                  )}
                </div>
                <div className="flex-1">
                  <div className="flex items-center gap-2">
                    <span className="font-medium text-[var(--text-primary)]">
                      @{githubStatus.username}
                    </span>
                    <a
                      href={`https://github.com/${githubStatus.username}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-[var(--text-tertiary)] hover:text-[var(--text-secondary)]"
                      aria-label="View GitHub profile"
                    >
                      <ExternalLink className="h-4 w-4" />
                    </a>
                  </div>
                  {githubStatus.connectedAt && (
                    <p className="text-sm text-[var(--text-tertiary)]">
                      Connected on {formatDate(githubStatus.connectedAt)}
                    </p>
                  )}
                </div>
                <div className="flex items-center gap-2 text-[var(--status-success)]">
                  <Check className="h-4 w-4" />
                  <span className="text-sm">Active</span>
                </div>
              </div>

              {/* Permissions List */}
              {githubStatus.permissions && githubStatus.permissions.length > 0 && (
                <div>
                  <h4 className="mb-3 flex items-center gap-2 text-sm font-medium text-[var(--text-primary)]">
                    <Shield className="h-4 w-4" />
                    Permissions
                  </h4>
                  <ul className="space-y-2">
                    {githubStatus.permissions.map((permission) => {
                      const permInfo = permissionDescriptions[permission];
                      return (
                        <li
                          key={permission}
                          className="flex items-center gap-3 rounded-lg bg-[var(--background-secondary)] px-3 py-2 text-sm"
                        >
                          <span className="text-[var(--text-tertiary)]">
                            {permInfo?.icon || <Check className="h-4 w-4" />}
                          </span>
                          <span className="text-[var(--text-secondary)]">
                            {permInfo?.description || permission}
                          </span>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              )}

              {/* Disconnect Section */}
              <div className="border-t border-[var(--border-default)] pt-4">
                {showDisconnectConfirm ? (
                  <div className="rounded-lg bg-[var(--status-error)]/10 p-4">
                    <p className="mb-3 text-sm text-[var(--text-primary)]">
                      Are you sure you want to disconnect your GitHub account? This will:
                    </p>
                    <ul className="mb-4 space-y-1 text-sm text-[var(--text-secondary)]">
                      <li className="flex items-center gap-2">
                        <X className="h-3 w-3 text-[var(--status-error)]" />
                        Revoke access to your repositories
                      </li>
                      <li className="flex items-center gap-2">
                        <X className="h-3 w-3 text-[var(--status-error)]" />
                        Remove stored OAuth tokens
                      </li>
                      <li className="flex items-center gap-2">
                        <X className="h-3 w-3 text-[var(--status-error)]" />
                        Disable GitHub-based deployments
                      </li>
                    </ul>
                    <div className="flex gap-2">
                      <Button
                        variant="danger"
                        size="sm"
                        onClick={handleDisconnect}
                        loading={actionLoading}
                      >
                        Yes, Disconnect
                      </Button>
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => setShowDisconnectConfirm(false)}
                        disabled={actionLoading}
                      >
                        Cancel
                      </Button>
                    </div>
                  </div>
                ) : (
                  <Button
                    variant="secondary"
                    onClick={() => setShowDisconnectConfirm(true)}
                  >
                    Disconnect GitHub
                  </Button>
                )}
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <p className="text-sm text-[var(--text-secondary)]">
                Connect your GitHub account to:
              </p>
              <ul className="space-y-2 text-sm text-[var(--text-secondary)]">
                <li className="flex items-center gap-2">
                  <Check className="h-4 w-4 text-[var(--status-success)]" />
                  Deploy directly from your repositories
                </li>
                <li className="flex items-center gap-2">
                  <Check className="h-4 w-4 text-[var(--status-success)]" />
                  Automatic deployments on push
                </li>
                <li className="flex items-center gap-2">
                  <Check className="h-4 w-4 text-[var(--status-success)]" />
                  Access private repositories
                </li>
                <li className="flex items-center gap-2">
                  <Check className="h-4 w-4 text-[var(--status-success)]" />
                  Manage deployment workflows
                </li>
              </ul>
              <Button onClick={handleConnect} loading={actionLoading}>
                <Github className="h-4 w-4" />
                Connect GitHub
              </Button>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Future Integrations Placeholder */}
      <Card className="opacity-60">
        <CardHeader>
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[var(--background-tertiary)]">
              <svg className="h-5 w-5" viewBox="0 0 24 24" fill="currentColor">
                <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-1 17.93c-3.95-.49-7-3.85-7-7.93 0-.62.08-1.21.21-1.79L9 15v1c0 1.1.9 2 2 2v1.93zm6.9-2.54c-.26-.81-1-1.39-1.9-1.39h-1v-3c0-.55-.45-1-1-1H8v-2h2c.55 0 1-.45 1-1V7h2c1.1 0 2-.9 2-2v-.41c2.93 1.19 5 4.06 5 7.41 0 2.08-.8 3.97-2.1 5.39z" />
              </svg>
            </div>
            <div>
              <CardTitle>More Integrations</CardTitle>
              <CardDescription>
                Additional integrations coming soon
              </CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-[var(--text-tertiary)]">
            Support for GitLab, Bitbucket, and other services will be available in future updates.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
