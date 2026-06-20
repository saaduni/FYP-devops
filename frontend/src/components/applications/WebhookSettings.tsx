'use client';

import React from 'react';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import {
  Copy,
  Check,
  ExternalLink,
  GitCommit,
  RotateCcw,
  AlertTriangle,
  CheckCircle,
  XCircle,
  Loader2,
  Webhook,
  RefreshCw,
} from 'lucide-react';

interface WebhookInfo {
  webhook_url: string;
  webhook_secret: string;
  content_type: string;
  events: string[];
  repo: string;
  branch: string;
  instructions: string[];
}

interface DeploymentVersion {
  deploymentId: string;
  version: number | null;
  status: string;
  commitSha: string | null;
  commitMessage: string | null;
  branch: string | null;
  trigger: string;
  pusher: string | null;
  url: string | null;
  rollbackTargetId: string | null;
  rollbackReason: string | null;
  createdAt: string | null;
  completedAt: string | null;
}

interface WebhookSettingsProps {
  appId: string;
}

export function WebhookSettings({ appId }: WebhookSettingsProps) {
  const [webhookInfo, setWebhookInfo] = React.useState<WebhookInfo | null>(null);
  const [versions, setVersions] = React.useState<DeploymentVersion[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [copiedField, setCopiedField] = React.useState<string | null>(null);

  const fetchData = React.useCallback(async () => {
    try {
      const [webhookRes, versionsRes] = await Promise.allSettled([
        fetch(`/api/webhooks/github/info/${appId}`, { credentials: 'include' }),
        fetch(`/api/deployments/versions/${appId}`, { credentials: 'include' }),
      ]);

      if (webhookRes.status === 'fulfilled' && webhookRes.value.ok) {
        setWebhookInfo(await webhookRes.value.json());
      }
      if (versionsRes.status === 'fulfilled' && versionsRes.value.ok) {
        const data = await versionsRes.value.json();
        setVersions(data.versions || []);
      }
    } catch (error) {
      console.error('Failed to fetch webhook data:', error);
    } finally {
      setLoading(false);
    }
  }, [appId]);

  React.useEffect(() => {
    fetchData();
  }, [fetchData]);

  const copyToClipboard = async (text: string, field: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedField(field);
      setTimeout(() => setCopiedField(null), 2000);
    } catch {
      // Fallback for non-secure contexts
      const textarea = document.createElement('textarea');
      textarea.value = text;
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand('copy');
      document.body.removeChild(textarea);
      setCopiedField(field);
      setTimeout(() => setCopiedField(null), 2000);
    }
  };

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="h-48 bg-[var(--background-tertiary)] rounded-lg animate-pulse" />
        <div className="h-64 bg-[var(--background-tertiary)] rounded-lg animate-pulse" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Webhook Configuration */}
      <Card className="p-6">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <Webhook className="h-5 w-5 text-[var(--accent-primary)]" />
            <h3 className="text-lg font-semibold text-[var(--text-primary)]">
              GitHub Webhook
            </h3>
          </div>
          <Badge variant="info">Auto-Deploy</Badge>
        </div>

        <p className="text-sm text-[var(--text-secondary)] mb-4">
          Set up a GitHub webhook to automatically build and deploy your application
          when you push code. If the build fails, it will automatically roll back to
          the last working version.
        </p>

        {webhookInfo ? (
          <div className="space-y-4">
            {/* Webhook URL */}
            <div>
              <label className="text-xs font-medium text-[var(--text-tertiary)] uppercase tracking-wide">
                Payload URL
              </label>
              <div className="flex items-center gap-2 mt-1">
                <code className="flex-1 px-3 py-2 bg-[var(--background-tertiary)] rounded text-sm font-mono text-[var(--text-primary)] truncate">
                  {webhookInfo.webhook_url}
                </code>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => copyToClipboard(webhookInfo.webhook_url, 'url')}
                >
                  {copiedField === 'url' ? (
                    <Check className="h-4 w-4 text-green-500" />
                  ) : (
                    <Copy className="h-4 w-4" />
                  )}
                </Button>
              </div>
            </div>

            {/* Webhook Secret */}
            <div>
              <label className="text-xs font-medium text-[var(--text-tertiary)] uppercase tracking-wide">
                Secret
              </label>
              <div className="flex items-center gap-2 mt-1">
                <code className="flex-1 px-3 py-2 bg-[var(--background-tertiary)] rounded text-sm font-mono text-[var(--text-primary)] truncate">
                  {webhookInfo.webhook_secret}
                </code>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => copyToClipboard(webhookInfo.webhook_secret, 'secret')}
                >
                  {copiedField === 'secret' ? (
                    <Check className="h-4 w-4 text-green-500" />
                  ) : (
                    <Copy className="h-4 w-4" />
                  )}
                </Button>
              </div>
            </div>

            {/* Content Type & Events */}
            <div className="flex gap-6">
              <div>
                <label className="text-xs font-medium text-[var(--text-tertiary)] uppercase tracking-wide">
                  Content Type
                </label>
                <p className="text-sm text-[var(--text-primary)] mt-1">
                  {webhookInfo.content_type}
                </p>
              </div>
              <div>
                <label className="text-xs font-medium text-[var(--text-tertiary)] uppercase tracking-wide">
                  Events
                </label>
                <p className="text-sm text-[var(--text-primary)] mt-1">
                  {webhookInfo.events.join(', ')}
                </p>
              </div>
              <div>
                <label className="text-xs font-medium text-[var(--text-tertiary)] uppercase tracking-wide">
                  Branch
                </label>
                <p className="text-sm text-[var(--text-primary)] mt-1">
                  {webhookInfo.branch}
                </p>
              </div>
            </div>

            {/* Setup Instructions */}
            <details className="mt-2">
              <summary className="text-sm text-[var(--accent-primary)] cursor-pointer hover:underline">
                Setup Instructions
              </summary>
              <ol className="space-y-1 mt-2 pl-4">
                {webhookInfo.instructions.map((step, i) => (
                  <li key={i} className="text-sm text-[var(--text-secondary)]">
                    {step}
                  </li>
                ))}
              </ol>
            </details>

            {/* Link to GitHub Repo Settings */}
            {webhookInfo.repo && (
              <a
                href={`https://github.com/${webhookInfo.repo}/settings/hooks`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 text-sm text-[var(--accent-primary)] hover:underline mt-2"
              >
                Open GitHub Webhook Settings
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            )}
          </div>
        ) : (
          <div className="text-center py-6">
            <p className="text-sm text-[var(--text-tertiary)]">
              Connect a GitHub repository to enable webhook deployments.
            </p>
          </div>
        )}
      </Card>

      {/* Deployment Version History */}
      <Card className="p-6">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <GitCommit className="h-5 w-5 text-[var(--accent-primary)]" />
            <h3 className="text-lg font-semibold text-[var(--text-primary)]">
              Version History
            </h3>
          </div>
          <Button variant="ghost" size="sm" onClick={fetchData}>
            <RefreshCw className="h-4 w-4" />
          </Button>
        </div>

        {versions.length === 0 ? (
          <div className="text-center py-8">
            <p className="text-sm text-[var(--text-tertiary)]">
              No deployment versions yet.
            </p>
          </div>
        ) : (
          <div className="space-y-2">
            {versions.map((version) => (
              <VersionRow key={version.deploymentId} version={version} />
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}

function VersionRow({ version }: { version: DeploymentVersion }) {
  const statusIcon = {
    succeeded: <CheckCircle className="h-4 w-4 text-green-500" />,
    success: <CheckCircle className="h-4 w-4 text-green-500" />,
    completed: <CheckCircle className="h-4 w-4 text-green-500" />,
    failed: <XCircle className="h-4 w-4 text-red-500" />,
    building: <Loader2 className="h-4 w-4 text-blue-400 animate-spin" />,
    rolled_back: <RotateCcw className="h-4 w-4 text-yellow-500" />,
    rollback_failed: <AlertTriangle className="h-4 w-4 text-red-500" />,
  }[version.status] || <Loader2 className="h-4 w-4 text-gray-400" />;

  const triggerBadge = {
    webhook: { label: 'Webhook', variant: 'info' as const },
    auto_rollback: { label: 'Auto Rollback', variant: 'warning' as const },
    agent: { label: 'AI Pipeline', variant: 'neutral' as const },
    manual: { label: 'Manual', variant: 'neutral' as const },
  }[version.trigger] || { label: version.trigger, variant: 'neutral' as const };

  const timeAgo = version.createdAt
    ? getTimeAgo(new Date(version.createdAt))
    : '';

  return (
    <div className="flex items-center gap-3 p-3 rounded-lg bg-[var(--background-tertiary)] hover:bg-[var(--background-hover)] transition-colors">
      {/* Status Icon */}
      <div className="flex-shrink-0">{statusIcon}</div>

      {/* Version + Commit Info */}
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          {version.version != null && (
            <span className="text-sm font-semibold text-[var(--text-primary)]">
              v{version.version}
            </span>
          )}
          {version.commitSha && (
            <code className="text-xs text-[var(--text-tertiary)] font-mono">
              {version.commitSha.slice(0, 7)}
            </code>
          )}
          <Badge variant={triggerBadge.variant}>{triggerBadge.label}</Badge>
        </div>

        {version.commitMessage && (
          <p className="text-xs text-[var(--text-secondary)] truncate mt-0.5">
            {version.commitMessage}
          </p>
        )}

        {version.rollbackReason && (
          <p className="text-xs text-yellow-500 truncate mt-0.5">
            ↩ {version.rollbackReason}
          </p>
        )}
      </div>

      {/* Meta */}
      <div className="flex items-center gap-3 flex-shrink-0 text-xs text-[var(--text-tertiary)]">
        {version.pusher && <span>{version.pusher}</span>}
        {version.branch && (
          <span className="font-mono bg-[var(--background-secondary)] px-1.5 py-0.5 rounded">
            {version.branch}
          </span>
        )}
        {timeAgo && <span>{timeAgo}</span>}
      </div>
    </div>
  );
}

function getTimeAgo(date: Date): string {
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffSec = Math.floor(diffMs / 1000);
  const diffMin = Math.floor(diffSec / 60);
  const diffHr = Math.floor(diffMin / 60);
  const diffDay = Math.floor(diffHr / 24);

  if (diffDay > 0) return `${diffDay}d ago`;
  if (diffHr > 0) return `${diffHr}h ago`;
  if (diffMin > 0) return `${diffMin}m ago`;
  return 'just now';
}
