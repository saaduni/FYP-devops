'use client';

import * as React from 'react';
import { useState, useEffect } from 'react';
import Link from 'next/link';
import { Card } from '@/components/ui/card';
import { Badge, type BadgeVariant } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import type { Application, EnvironmentStatus } from '@/types';
import { Server, MapPin, Cpu, HardDrive, Rocket, Settings, ExternalLink, Database, Globe } from 'lucide-react';

interface ApplicationEnvironmentsTabProps {
  application: Application;
}

/**
 * Environments tab for application detail page
 * Shows real deployment architecture from AWS
 * Requirements: 4.6
 */
export function ApplicationEnvironmentsTab({
  application,
}: ApplicationEnvironmentsTabProps) {
  const [environments, setEnvironments] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchRealEnvironments();
  }, [application.appId]);

  const fetchRealEnvironments = async () => {
    try {
      const response = await fetch(`/api/applications/${application.appId}/environments`, {
        credentials: 'include',
        headers: {
          'Content-Type': 'application/json',
        },
      });

      if (!response.ok) {
        throw new Error('Failed to fetch environments');
      }

      const data = await response.json();
      setEnvironments(data.environments || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load environments');
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center p-8">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
      </div>
    );
  }

  if (error) {
    return (
      <Card padding="lg">
        <div className="text-center py-8">
          <p className="text-sm text-red-600 dark:text-red-400">{error}</p>
        </div>
      </Card>
    );
  }

  return (
    <div className="space-y-4">
      {environments.length === 0 ? (
        <Card padding="lg">
          <div className="text-center py-8">
            <Server className="h-8 w-8 text-[var(--text-tertiary)] mx-auto mb-3" />
            <p className="text-sm text-[var(--text-secondary)]">
              No environments deployed yet
            </p>
            <Link
              href={`/applications/${application.appId}/deploy`}
              className="text-xs text-[var(--accent-blue)] hover:underline mt-1 inline-block"
            >
              Deploy your application →
            </Link>
          </div>
        </Card>
      ) : (
        environments.map((env) => (
          <RealEnvironmentCard
            key={env.name}
            environment={env}
            appId={application.appId}
          />
        ))
      )}
    </div>
  );
}

function RealEnvironmentCard({
  environment,
  appId,
}: {
  environment: any;
  appId: string;
}) {
  const { name, status, deployment_type, architecture } = environment;

  return (
    <Card padding="none" className="overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between p-4 border-b border-[var(--border-default)] bg-[var(--background-tertiary)]">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-md bg-[var(--accent-blue)]/10 flex items-center justify-center">
            <Server className="h-4 w-4 text-[var(--accent-blue)]" />
          </div>
          <div>
            <h3 className="text-sm font-medium text-[var(--text-primary)] capitalize">
              {name}
            </h3>
            <p className="text-xs text-[var(--text-tertiary)]">{deployment_type}</p>
          </div>
        </div>
        <Badge variant={status === 'active' ? 'success' : 'neutral'}>
          {status}
        </Badge>
      </div>

      {/* Architecture */}
      <div className="p-4">
        <h4 className="text-xs font-semibold text-[var(--text-tertiary)] mb-3">
          ARCHITECTURE
        </h4>

        {/* ECS Architecture */}
        {deployment_type === 'ecs_app' && architecture.compute && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="border border-[var(--border-default)] rounded-lg p-3">
              <div className="flex items-center gap-2 mb-2">
                <Cpu className="h-4 w-4 text-[var(--accent-blue)]" />
                <h5 className="text-xs font-medium text-[var(--text-primary)]">Compute</h5>
              </div>
              <dl className="space-y-1 text-xs">
                <div className="flex justify-between">
                  <dt className="text-[var(--text-tertiary)]">Type</dt>
                  <dd className="text-[var(--text-secondary)]">{architecture.compute.type}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-[var(--text-tertiary)]">Cluster</dt>
                  <dd className="text-[var(--text-secondary)] font-mono text-[10px] truncate max-w-[150px]" title={architecture.compute.cluster}>
                    {architecture.compute.cluster}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-[var(--text-tertiary)]">CPU</dt>
                  <dd className="text-[var(--text-secondary)]">{architecture.container.cpu}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-[var(--text-tertiary)]">Memory</dt>
                  <dd className="text-[var(--text-secondary)]">{architecture.container.memory} MB</dd>
                </div>
              </dl>
            </div>

            <div className="border border-[var(--border-default)] rounded-lg p-3">
              <div className="flex items-center gap-2 mb-2">
                <Globe className="h-4 w-4 text-[var(--accent-green)]" />
                <h5 className="text-xs font-medium text-[var(--text-primary)]">Load Balancer</h5>
              </div>
              <dl className="space-y-1 text-xs">
                <div>
                  <dt className="text-[var(--text-tertiary)] mb-1">URL</dt>
                  <dd className="text-[var(--accent-blue)] font-mono text-[10px] break-all">
                    <a href={architecture.networking.url} target="_blank" rel="noopener noreferrer" className="hover:underline">
                      {architecture.networking.url}
                    </a>
                  </dd>
                </div>
              </dl>
            </div>
          </div>
        )}

        {/* Static Site Architecture */}
        {deployment_type === 'static_site' && architecture.storage && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="border border-[var(--border-default)] rounded-lg p-3">
              <div className="flex items-center gap-2 mb-2">
                <HardDrive className="h-4 w-4 text-[var(--accent-blue)]" />
                <h5 className="text-xs font-medium text-[var(--text-primary)]">Storage</h5>
              </div>
              <dl className="space-y-1 text-xs">
                <div className="flex justify-between">
                  <dt className="text-[var(--text-tertiary)]">Type</dt>
                  <dd className="text-[var(--text-secondary)]">{architecture.storage.type}</dd>
                </div>
                <div>
                  <dt className="text-[var(--text-tertiary)] mb-1">Bucket</dt>
                  <dd className="text-[var(--text-secondary)] font-mono text-[10px] break-all">
                    {architecture.storage.bucket}
                  </dd>
                </div>
              </dl>
            </div>

            <div className="border border-[var(--border-default)] rounded-lg p-3">
              <div className="flex items-center gap-2 mb-2">
                <Globe className="h-4 w-4 text-[var(--accent-green)]" />
                <h5 className="text-xs font-medium text-[var(--text-primary)]">CDN</h5>
              </div>
              <dl className="space-y-1 text-xs">
                <div className="flex justify-between">
                  <dt className="text-[var(--text-tertiary)]">Type</dt>
                  <dd className="text-[var(--text-secondary)]">{architecture.cdn.type}</dd>
                </div>
                <div>
                  <dt className="text-[var(--text-tertiary)] mb-1">URL</dt>
                  <dd className="text-[var(--accent-blue)] font-mono text-[10px] break-all">
                    <a href={architecture.cdn.url} target="_blank" rel="noopener noreferrer" className="hover:underline">
                      {architecture.cdn.url}
                    </a>
                  </dd>
                </div>
              </dl>
            </div>
          </div>
        )}

        {/* Database (if exists) */}
        {architecture.database && (
          <div className="mt-3 border border-[var(--border-default)] rounded-lg p-3">
            <div className="flex items-center gap-2 mb-2">
              <Database className="h-4 w-4 text-[var(--accent-purple)]" />
              <h5 className="text-xs font-medium text-[var(--text-primary)]">Database</h5>
            </div>
            <dl className="space-y-1 text-xs">
              <div className="flex justify-between">
                <dt className="text-[var(--text-tertiary)]">Type</dt>
                <dd className="text-[var(--text-secondary)]">{architecture.database.type}</dd>
              </div>
              <div>
                <dt className="text-[var(--text-tertiary)] mb-1">Endpoint</dt>
                <dd className="text-[var(--text-secondary)] font-mono text-[10px] break-all">
                  {architecture.database.endpoint}
                </dd>
              </div>
            </dl>
          </div>
        )}
      </div>
    </Card>
  );
}

function getEnvironmentStatusVariant(status: EnvironmentStatus): BadgeVariant {
  switch (status) {
    case 'active':
      return 'success';
    case 'deploying':
      return 'info';
    case 'failed':
      return 'error';
    case 'stopped':
      return 'neutral';
    default:
      return 'neutral';
  }
}

ApplicationEnvironmentsTab.displayName = 'ApplicationEnvironmentsTab';

