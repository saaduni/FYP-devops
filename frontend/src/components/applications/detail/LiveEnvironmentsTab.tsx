'use client';

import * as React from 'react';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import {
  Loader2,
  Server,
  Cloud,
  Database,
  Globe,
  HardDrive,
  Cpu,
  ExternalLink,
  Box,
  Layers,
  Zap,
  AlertCircle,
} from 'lucide-react';


interface ArchitectureSection {
  [key: string]: any;
}

interface EnvironmentData {
  name: string;
  status: string;
  deployment_type: string;
  architecture: Record<string, ArchitectureSection>;
  resources: Record<string, string>;
}

interface LiveEnvironmentsTabProps {
  appId: string;
}

/**
 * Live Environments Tab — fetches real deployment architecture
 * from the backend instead of showing mock data.
 */
export function LiveEnvironmentsTab({ appId }: LiveEnvironmentsTabProps) {
  const [environments, setEnvironments] = React.useState<EnvironmentData[]>([]);
  const [isLoading, setIsLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    fetchEnvironments();
  }, [appId]);

  const fetchEnvironments = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const response = await fetch(`/api/applications/${appId}/environments`, {
        credentials: 'include',
      });

      if (!response.ok) {
        throw new Error('Failed to fetch environments');
      }

      const data = await response.json();
      setEnvironments(data.environments || []);
    } catch (err: any) {
      setError(err.message || 'Failed to load environments');
    } finally {
      setIsLoading(false);
    }
  };

  if (isLoading) {
    return (
      <Card padding="lg">
        <div className="flex items-center justify-center py-12">
          <Loader2 className="h-6 w-6 animate-spin text-[var(--text-tertiary)]" />
          <span className="ml-2 text-sm text-[var(--text-secondary)]">
            Loading deployment architecture...
          </span>
        </div>
      </Card>
    );
  }

  if (error) {
    return (
      <Card padding="lg">
        <div className="flex items-center gap-3 text-[var(--status-error)]">
          <AlertCircle className="h-5 w-5 flex-shrink-0" />
          <div>
            <p className="text-sm font-medium">Failed to load environments</p>
            <p className="text-xs text-[var(--text-tertiary)]">{error}</p>
          </div>
        </div>
      </Card>
    );
  }

  if (environments.length === 0) {
    return (
      <Card padding="lg">
        <div className="text-center py-12">
          <div className="w-14 h-14 rounded-full bg-[var(--background-tertiary)] flex items-center justify-center mx-auto mb-4">
            <Cloud className="h-7 w-7 text-[var(--text-tertiary)]" />
          </div>
          <h3 className="text-sm font-medium text-[var(--text-primary)] mb-1">
            No environments deployed yet
          </h3>
          <p className="text-xs text-[var(--text-tertiary)] max-w-sm mx-auto">
            Deploy your application to see your infrastructure architecture here.
            Each deployment type (ECS, Lambda, Static Site) will show its specific resources.
          </p>
        </div>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      {environments.map((env, index) => (
        <EnvironmentArchitectureCard key={index} environment={env} />
      ))}
    </div>
  );
}

function EnvironmentArchitectureCard({ environment }: { environment: EnvironmentData }) {
  const isActive = environment.status === 'active';

  const deployTypeLabel: Record<string, string> = {
    static_site: 'Static Site (S3 + CloudFront)',
    ecs_app: 'Containerized (ECS Fargate)',
    ecs_with_db: 'Container + Database (ECS + RDS)',
    lambda: 'Serverless (Lambda + API Gateway)',
  };

  const deployTypeIcon: Record<string, React.ReactNode> = {
    static_site: <Globe className="h-5 w-5" />,
    ecs_app: <Box className="h-5 w-5" />,
    ecs_with_db: <Database className="h-5 w-5" />,
    lambda: <Zap className="h-5 w-5" />,
  };

  return (
    <Card padding="none" className="overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-5 py-4 bg-[var(--background-tertiary)] border-b border-[var(--border-default)]">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-lg bg-[var(--accent-blue)]/10 flex items-center justify-center text-[var(--accent-blue)]">
            {deployTypeIcon[environment.deployment_type] || <Server className="h-5 w-5" />}
          </div>
          <div>
            <h3 className="text-sm font-semibold text-[var(--text-primary)] capitalize">
              {environment.name}
            </h3>
            <p className="text-xs text-[var(--text-tertiary)]">
              {deployTypeLabel[environment.deployment_type] || environment.deployment_type}
            </p>
          </div>
        </div>
        <Badge variant={isActive ? 'success' : 'neutral'} dot={isActive}>
          {environment.status}
        </Badge>
      </div>

      {/* Architecture Sections */}
      <div className="p-5 space-y-5">
        {Object.entries(environment.architecture).map(([sectionName, sectionData]) => (
          <ArchitectureSection key={sectionName} name={sectionName} data={sectionData} />
        ))}
      </div>
    </Card>
  );
}

function ArchitectureSection({ name, data }: { name: string; data: Record<string, any> }) {
  const sectionIcons: Record<string, React.ReactNode> = {
    compute: <Cpu className="h-4 w-4" />,
    storage: <HardDrive className="h-4 w-4" />,
    cdn: <Globe className="h-4 w-4" />,
    networking: <Layers className="h-4 w-4" />,
    container: <Box className="h-4 w-4" />,
    database: <Database className="h-4 w-4" />,
    api: <Zap className="h-4 w-4" />,
    logging: <Server className="h-4 w-4" />,
  };

  const sectionColors: Record<string, string> = {
    compute: 'var(--accent-blue)',
    storage: 'var(--accent-purple)',
    cdn: 'var(--status-success)',
    networking: 'var(--accent-blue)',
    container: 'var(--status-info)',
    database: 'var(--status-warning)',
    api: 'var(--accent-purple)',
    logging: 'var(--text-tertiary)',
  };

  const color = sectionColors[name] || 'var(--text-secondary)';

  return (
    <div>
      <div className="flex items-center gap-2 mb-3">
        <div style={{ color }} className="flex-shrink-0">
          {sectionIcons[name] || <Server className="h-4 w-4" />}
        </div>
        <h4 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-tertiary)]">
          {name}
        </h4>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pl-6">
        {Object.entries(data).map(([key, value]) => {
          if (!value) return null;

          const isUrl =
            typeof value === 'string' &&
            (value.startsWith('http://') || value.startsWith('https://'));

          return (
            <div
              key={key}
              className="flex flex-col gap-0.5 px-3 py-2 rounded-lg bg-[var(--background-tertiary)] border border-[var(--border-default)]"
            >
              <span className="text-[10px] uppercase tracking-wider text-[var(--text-tertiary)] font-medium">
                {key.replace(/_/g, ' ')}
              </span>
              {isUrl ? (
                <a
                  href={value}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-xs text-[var(--accent-blue)] hover:underline flex items-center gap-1 truncate"
                >
                  {value.replace(/^https?:\/\//, '')}
                  <ExternalLink className="h-2.5 w-2.5 flex-shrink-0" />
                </a>
              ) : (
                <span className="text-xs text-[var(--text-primary)] font-mono truncate" title={String(value)}>
                  {String(value)}
                </span>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

LiveEnvironmentsTab.displayName = 'LiveEnvironmentsTab';
