'use client';

import * as React from 'react';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import type { Deployment } from '@/types';
import {
  CheckCircle, XCircle, Loader2, Clock, ExternalLink, Rocket,
  GitCommit, GitBranch, Server, Globe, Activity
} from 'lucide-react';


interface ApplicationLiveStatusProps {
  appId: string;
  initialDeployments: Deployment[];
}

/**
 * Client component that polls for live deployment data.
 * Shows: active deployment progress, recent deployments with proper status,
 * infrastructure info, and live logs.
 */
export function ApplicationLiveStatus({ appId, initialDeployments }: ApplicationLiveStatusProps) {
  const [deployments, setDeployments] = React.useState<Deployment[]>(initialDeployments);

  // Poll for deployment updates every 10s
  React.useEffect(() => {
    const fetchDeployments = async () => {
      try {
        const token = typeof document !== 'undefined' ? document.cookie.match(/auth_token=([^;]+)/)?.[1] : null;

        const res = await fetch(`/api/deployments?app_id=${appId}&limit=10`, {
          credentials: 'include',
        });
        if (res.ok) {
          const data = await res.json();
          const list = Array.isArray(data) ? data : data.data || [];
          if (list.length > 0) setDeployments(list);
        }
      } catch {}
    };

    // Initial fetch
    fetchDeployments();
    const interval = setInterval(fetchDeployments, 10000);
    return () => clearInterval(interval);
  }, [appId]);

  // Find active deployment
  const activeDeployment = deployments.find(
    d => d.status === 'pending' || d.status === 'applying' || d.status === 'in_progress' || d.status === 'deploying' || d.status === 'building' || d.status === 'starting'
  );

  const latestDeployment = deployments[0];
  const deployedUrl = deployments.find(d => (d.status === 'succeeded' || d.status === 'completed') && d.url)?.url;



  return (
    <div className="space-y-4">
      {/* Active Deployment Banner */}
      {activeDeployment && (
        <Card padding="none">
          <div className="p-4 bg-gradient-to-r from-blue-500/10 via-purple-500/10 to-blue-500/10 border border-blue-500/20 rounded-xl">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <Loader2 className="h-4 w-4 text-blue-400 animate-spin" />
                <span className="text-sm font-medium text-blue-400">Deployment in progress</span>
              </div>
              <Badge variant="info" dot>{activeDeployment.status}</Badge>
            </div>
            {activeDeployment.currentStep && (
              <p className="text-xs text-[var(--text-secondary)] mb-2">{activeDeployment.currentStep}</p>
            )}
            <div className="h-2 bg-[var(--background-tertiary)] rounded-full overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-[var(--accent-blue)] to-[var(--accent-purple)] transition-all duration-700 ease-out"
                style={{ width: `${activeDeployment.progress || 5}%` }}
              />
            </div>
            <p className="text-[10px] text-[var(--text-tertiary)] mt-1">{activeDeployment.progress || 0}% complete</p>
          </div>
        </Card>
      )}

      {/* Deployed URL */}
      {deployedUrl && !activeDeployment && (
        <a
          href={deployedUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="flex items-center gap-3 px-4 py-3 rounded-xl bg-emerald-500/8 border border-emerald-500/20 hover:bg-emerald-500/15 transition-all group"
        >
          <div className="w-8 h-8 rounded-lg bg-emerald-500/15 flex items-center justify-center">
            <Globe className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-xs text-[var(--text-tertiary)]">Live URL</p>
            <p className="text-sm font-medium text-emerald-400 truncate group-hover:underline">
              {deployedUrl.replace(/^https?:\/\//, '')}
            </p>
          </div>
          <ExternalLink className="h-4 w-4 text-emerald-400/50 group-hover:text-emerald-400 transition-colors" />
        </a>
      )}

      {/* Recent Deployments */}
      <Card padding="lg">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-medium text-[var(--text-secondary)]">
            Recent Deployments
          </h3>
          <span className="text-xs text-[var(--text-tertiary)]">{deployments.length} total</span>
        </div>

        {deployments.length === 0 ? (
          <div className="text-center py-6">
            <Rocket className="h-8 w-8 text-[var(--text-tertiary)] mx-auto mb-2" />
            <p className="text-sm text-[var(--text-tertiary)]">No deployments yet</p>
          </div>
        ) : (
          <div className="space-y-2">
            {deployments.slice(0, 5).map((d) => (
              <DeploymentRow key={d.deploymentId || d.deployment_id} deployment={d} />
            ))}
          </div>
        )}
      </Card>

      {/* Infrastructure Info */}
      {latestDeployment?.resources && (
        <Card padding="lg">
          <h3 className="text-sm font-medium text-[var(--text-secondary)] mb-3">
            <Server className="h-4 w-4 inline mr-1.5" />
            Infrastructure
          </h3>
          <InfrastructureInfo resources={latestDeployment.resources} deployment_type={latestDeployment.deployment_type} />
        </Card>
      )}

    </div>
  );
}

function DeploymentRow({ deployment: d }: { deployment: Deployment }) {
  const isActive = d.status === 'pending' || d.status === 'applying' || d.status === 'in_progress' || d.status === 'deploying' || d.status === 'building';
  const isSuccess = d.status === 'succeeded' || d.status === 'completed';
  const isFailed = d.status === 'failed';

  return (
    <div className="flex items-center justify-between p-3 rounded-lg bg-[var(--background-tertiary)] hover:bg-[var(--background-hover)] transition-colors">
      <div className="flex items-center gap-3">
        {isSuccess && <CheckCircle className="h-4 w-4 text-emerald-400" />}
        {isFailed && <XCircle className="h-4 w-4 text-red-400" />}
        {isActive && <Loader2 className="h-4 w-4 text-blue-400 animate-spin" />}
        {!isSuccess && !isFailed && !isActive && <Clock className="h-4 w-4 text-[var(--text-tertiary)]" />}
        <div>
          <div className="flex items-center gap-2">
            <span className="text-sm font-medium text-[var(--text-primary)]">
              {d.trigger === 'webhook' ? 'Auto Deploy' : d.trigger === 'env_vars_update' ? 'Env Update' : 'Deployment'}
            </span>
            {d.version && (
              <Badge variant="neutral" className="text-[10px]">v{d.version}</Badge>
            )}
          </div>
          <div className="flex items-center gap-2 text-[10px] text-[var(--text-tertiary)] mt-0.5">
            {d.branch && (
              <span className="flex items-center gap-0.5">
                <GitBranch className="h-3 w-3" />
                {d.branch}
              </span>
            )}
            {(d.commitSha || d.commit_sha) && (
              <span className="flex items-center gap-0.5 font-mono">
                <GitCommit className="h-3 w-3" />
                {((d.commitSha || d.commit_sha) || '').slice(0, 7)}
              </span>
            )}
            {d.deployment_type && (
              <Badge variant="neutral" className="text-[9px]">{d.deployment_type}</Badge>
            )}
            {d.startTime && (
              <span>{getRelativeTime(d.startTime)}</span>
            )}
          </div>
        </div>
      </div>
      <div className="flex items-center gap-2">
        <Badge
          variant={isSuccess ? 'success' : isFailed ? 'error' : isActive ? 'info' : 'neutral'}
          dot={isActive}
        >
          {d.status}
        </Badge>
        {d.url && isSuccess && (
          <a
            href={d.url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-[var(--text-tertiary)] hover:text-emerald-400 transition-colors"
          >
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
        )}
      </div>
    </div>
  );
}

function InfrastructureInfo({ resources, deployment_type }: { resources: any; deployment_type?: string }) {
  // resources can be an array or object
  const resourceList = Array.isArray(resources) ? resources : [];

  if (resourceList.length === 0 && !deployment_type) return null;

  const findResource = (type: string) => resourceList.find((r: any) => r.type === type);

  const ecr = findResource('ecr');
  const alb = findResource('alb');
  const cluster = findResource('ecs_cluster');
  const service = findResource('ecs_service');
  const sg = findResource('security_group');
  const tg = findResource('target_group');

  return (
    <div className="grid grid-cols-2 gap-3">
      {deployment_type && (
        <InfoItem label="Type" value={deployment_type.replace(/_/g, ' ').toUpperCase()} />
      )}
      {alb && <InfoItem label="Load Balancer" value={alb.name || alb.dns_name || '-'} />}
      {cluster && <InfoItem label="Cluster" value={cluster.name || '-'} />}
      {service && <InfoItem label="Service" value={service.name || '-'} />}
      {ecr && <InfoItem label="Registry" value={ecr.uri?.split('/').pop() || ecr.name || '-'} />}
      {sg && <InfoItem label="Security Group" value={sg.id || sg.name || '-'} />}
      {tg && <InfoItem label="Target Group" value={tg.name || '-'} />}
    </div>
  );
}

function InfoItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="px-3 py-2 rounded-lg bg-[var(--background-tertiary)]">
      <p className="text-[10px] text-[var(--text-tertiary)] uppercase tracking-wider">{label}</p>
      <p className="text-xs font-mono text-[var(--text-primary)] truncate mt-0.5" title={value}>{value}</p>
    </div>
  );
}

function getRelativeTime(dateString: string): string {
  if (!dateString) return '';
  const date = new Date(dateString);
  if (isNaN(date.getTime())) return '';
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffMins = Math.floor(diffMs / 60000);
  const diffHours = Math.floor(diffMins / 60);
  const diffDays = Math.floor(diffHours / 24);

  if (diffMins < 1) return 'just now';
  if (diffMins < 60) return `${diffMins}m ago`;
  if (diffHours < 24) return `${diffHours}h ago`;
  if (diffDays < 7) return `${diffDays}d ago`;
  return date.toLocaleDateString();
}

ApplicationLiveStatus.displayName = 'ApplicationLiveStatus';
