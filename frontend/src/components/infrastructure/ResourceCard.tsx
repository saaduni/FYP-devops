'use client';

import * as React from 'react';
import { cn } from '@/lib/utils';
import type { ProvisionedResource } from '@/types';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Server,
  Database,
  HardDrive,
  Zap,
  Network,
  Shield,
  Globe,
  ChevronDown,
  ChevronUp,
  Pencil,
  DollarSign,
} from 'lucide-react';

export interface ResourceCardProps {
  resource: ProvisionedResource;
  expanded?: boolean;
  onExpand: () => void;
  onEdit: () => void;
  className?: string;
}

/**
 * Individual resource card with details.
 * Shows:
 * - Resource type and name
 * - Key configuration (instance type, storage, etc.)
 * - Current status and metrics
 * - Cost contribution
 * - Edit button (opens inline editor or modal)
 */
export function ResourceCard({
  resource,
  expanded = false,
  onExpand,
  onEdit,
  className,
}: ResourceCardProps) {
  const Icon = getResourceIcon(resource.resourceType);
  const statusVariant = getStatusVariant(resource.status);
  const configSummary = getConfigSummary(resource);

  return (
    <Card
      hover
      padding="none"
      className={cn(
        'overflow-hidden transition-all duration-200',
        expanded && 'ring-1 ring-[var(--border-hover)]',
        className
      )}
    >
      {/* Main content - always visible */}
      <div className="p-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            {/* Resource icon */}
            <div
              className={cn(
                'flex h-10 w-10 shrink-0 items-center justify-center rounded-lg',
                getResourceIconBg(resource.resourceType)
              )}
            >
              <Icon className="h-5 w-5 text-white" />
            </div>

            {/* Resource info */}
            <div className="min-w-0">
              <h4 className="truncate font-medium text-[var(--text-primary)]">
                {resource.name}
              </h4>
              <p className="text-sm text-[var(--text-secondary)]">
                {formatResourceType(resource.resourceType)}
              </p>
            </div>
          </div>

          {/* Status badge */}
          <Badge variant={statusVariant} dot={resource.status === 'provisioning' || resource.status === 'updating'}>
            {formatStatus(resource.status)}
          </Badge>
        </div>

        {/* Config summary */}
        {configSummary && (
          <p className="mt-3 text-sm text-[var(--text-tertiary)]">
            {configSummary}
          </p>
        )}

        {/* Cost and actions */}
        <div className="mt-4 flex items-center justify-between">
          <div className="flex items-center gap-1 text-sm text-[var(--text-secondary)]">
            <DollarSign className="h-4 w-4" />
            <span>${resource.costPerMonth.toFixed(2)}/mo</span>
          </div>

          <div className="flex items-center gap-2">
            <Button
              variant="ghost"
              size="sm"
              onClick={onEdit}
              aria-label={`Edit ${resource.name}`}
            >
              <Pencil className="h-4 w-4" />
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={onExpand}
              aria-label={expanded ? 'Collapse details' : 'Expand details'}
              aria-expanded={expanded}
            >
              {expanded ? (
                <ChevronUp className="h-4 w-4" />
              ) : (
                <ChevronDown className="h-4 w-4" />
              )}
            </Button>
          </div>
        </div>
      </div>

      {/* Expanded details */}
      {expanded && (
        <div className="border-t border-[var(--border-default)] bg-[var(--background-tertiary)] p-4">
          <h5 className="mb-3 text-xs font-medium uppercase tracking-wider text-[var(--text-tertiary)]">
            Configuration
          </h5>
          <dl className="space-y-2">
            {Object.entries(resource.configuration).map(([key, value]) => (
              <div key={key} className="flex justify-between text-sm">
                <dt className="text-[var(--text-secondary)]">{formatConfigKey(key)}</dt>
                <dd className="font-mono text-[var(--text-primary)]">
                  {formatConfigValue(value)}
                </dd>
              </div>
            ))}
          </dl>

          {/* Timestamps */}
          <div className="mt-4 border-t border-[var(--border-subtle)] pt-4">
            <div className="flex justify-between text-xs text-[var(--text-tertiary)]">
              <span>Created</span>
              <span>{new Date(resource.createdAt).toLocaleDateString()}</span>
            </div>
            <div className="mt-1 flex justify-between text-xs text-[var(--text-tertiary)]">
              <span>Updated</span>
              <span>{new Date(resource.updatedAt).toLocaleDateString()}</span>
            </div>
          </div>
        </div>
      )}
    </Card>
  );
}

/**
 * Get icon component for resource type
 */
function getResourceIcon(type: ProvisionedResource['resourceType']) {
  const icons: Record<ProvisionedResource['resourceType'], typeof Server> = {
    ec2: Server,
    rds: Database,
    s3: HardDrive,
    lambda: Zap,
    vpc: Network,
    security_group: Shield,
    load_balancer: Globe,
  };
  return icons[type] || Server;
}

/**
 * Get background color for resource icon
 */
function getResourceIconBg(type: ProvisionedResource['resourceType']): string {
  const colors: Record<ProvisionedResource['resourceType'], string> = {
    ec2: 'bg-orange-500',
    rds: 'bg-blue-500',
    s3: 'bg-green-500',
    lambda: 'bg-amber-500',
    vpc: 'bg-purple-500',
    security_group: 'bg-red-500',
    load_balancer: 'bg-cyan-500',
  };
  return colors[type] || 'bg-gray-500';
}

/**
 * Get badge variant for status
 */
function getStatusVariant(status: ProvisionedResource['status']) {
  const variants: Record<ProvisionedResource['status'], 'success' | 'warning' | 'error' | 'info' | 'neutral'> = {
    active: 'success',
    provisioning: 'info',
    updating: 'warning',
    deleting: 'warning',
    failed: 'error',
  };
  return variants[status] || 'neutral';
}

/**
 * Format resource type for display
 */
function formatResourceType(type: string): string {
  const labels: Record<string, string> = {
    ec2: 'EC2 Instance',
    rds: 'RDS Database',
    s3: 'S3 Bucket',
    lambda: 'Lambda Function',
    vpc: 'VPC',
    security_group: 'Security Group',
    load_balancer: 'Load Balancer',
  };
  return labels[type] || type;
}

/**
 * Format status for display
 */
function formatStatus(status: string): string {
  return status.charAt(0).toUpperCase() + status.slice(1).replace(/_/g, ' ');
}

/**
 * Get configuration summary based on resource type
 */
function getConfigSummary(resource: ProvisionedResource): string | null {
  const config = resource.configuration;
  
  switch (resource.resourceType) {
    case 'ec2':
      return `${config.instanceType || 't3.micro'} • ${config.storage || '20'}GB`;
    case 'rds':
      return `${config.engine || 'PostgreSQL'} • ${config.instanceClass || 'db.t3.micro'}`;
    case 's3':
      return `${config.storageClass || 'Standard'} • ${config.versioning ? 'Versioned' : 'No versioning'}`;
    case 'lambda':
      return `${config.runtime || 'nodejs18.x'} • ${config.memory || 128}MB`;
    case 'vpc':
      return `${config.cidrBlock || '10.0.0.0/16'} • ${config.subnets || 2} subnets`;
    case 'security_group':
      return `${config.inboundRules || 0} inbound • ${config.outboundRules || 0} outbound`;
    case 'load_balancer':
      return `${config.type || 'Application'} • ${config.scheme || 'internet-facing'}`;
    default:
      return null;
  }
}

/**
 * Format configuration key for display
 */
function formatConfigKey(key: string): string {
  return key
    .replace(/([A-Z])/g, ' $1')
    .replace(/_/g, ' ')
    .replace(/^./, (str) => str.toUpperCase())
    .trim();
}

/**
 * Format configuration value for display
 */
function formatConfigValue(value: unknown): string {
  if (value === null || value === undefined) return '-';
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (typeof value === 'object') return JSON.stringify(value);
  return String(value);
}
