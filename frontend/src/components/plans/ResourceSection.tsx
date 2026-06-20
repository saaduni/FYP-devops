'use client';

import * as React from 'react';
import * as Collapsible from '@radix-ui/react-collapsible';
import { Card } from '@/components/ui/card';
import { 
  ChevronDown, 
  Server, 
  Database, 
  HardDrive, 
  Cloud,
  Network,
  Shield,
  Layers,
  Box
} from 'lucide-react';
import { cn } from '@/lib/utils';
import type { PlanResource } from '@/types';

interface ResourceSectionProps {
  title: string;
  resources: PlanResource[];
  defaultExpanded?: boolean;
}

/**
 * Get icon for resource type
 */
function getResourceIcon(type: string): React.ReactNode {
  const iconClass = "h-4 w-4";
  
  switch (type.toLowerCase()) {
    case 'ec2':
    case 'compute':
      return <Server className={iconClass} />;
    case 'rds':
    case 'database':
      return <Database className={iconClass} />;
    case 's3':
    case 'storage':
      return <HardDrive className={iconClass} />;
    case 'lambda':
    case 'function':
      return <Cloud className={iconClass} />;
    case 'vpc':
    case 'networking':
      return <Network className={iconClass} />;
    case 'security_group':
    case 'security':
      return <Shield className={iconClass} />;
    case 'load_balancer':
    case 'elb':
      return <Layers className={iconClass} />;
    default:
      return <Box className={iconClass} />;
  }
}

/**
 * Get human-readable resource type label
 */
function getResourceTypeLabel(type: string): string {
  const labels: Record<string, string> = {
    ec2: 'EC2 Instances',
    rds: 'RDS Databases',
    s3: 'S3 Buckets',
    lambda: 'Lambda Functions',
    vpc: 'VPC Configuration',
    security_group: 'Security Groups',
    load_balancer: 'Load Balancers',
    compute: 'Compute Resources',
    database: 'Database Resources',
    storage: 'Storage Resources',
    networking: 'Networking',
    security: 'Security',
  };
  return labels[type.toLowerCase()] || type;
}

/**
 * Format configuration value for display
 */
function formatConfigValue(value: unknown): string {
  if (value === null || value === undefined) {
    return '-';
  }
  if (typeof value === 'boolean') {
    return value ? 'Yes' : 'No';
  }
  if (typeof value === 'number') {
    return value.toLocaleString();
  }
  if (Array.isArray(value)) {
    return value.join(', ');
  }
  if (typeof value === 'object') {
    return JSON.stringify(value);
  }
  return String(value);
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
 * ResourceSection Component
 * Collapsible section for each resource type showing resource details and configuration
 * Requirements: 6.4
 */
export function ResourceSection({
  title,
  resources,
  defaultExpanded = true,
}: ResourceSectionProps) {
  const [isOpen, setIsOpen] = React.useState(defaultExpanded);

  return (
    <Card padding="none" className="overflow-hidden">
      <Collapsible.Root open={isOpen} onOpenChange={setIsOpen}>
        {/* Header - Trigger */}
        <Collapsible.Trigger asChild>
          <button
            className={cn(
              "w-full flex items-center justify-between px-4 py-3",
              "bg-[var(--background-tertiary)] hover:bg-[var(--background-hover)]",
              "border-b border-[var(--border-default)] transition-colors",
              "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-blue)] focus-visible:ring-inset"
            )}
          >
            <div className="flex items-center gap-3">
              <span className="text-[var(--text-secondary)]">
                {getResourceIcon(title)}
              </span>
              <span className="text-sm font-medium text-[var(--text-primary)]">
                {getResourceTypeLabel(title)}
              </span>
              <span className="text-xs text-[var(--text-tertiary)] bg-[var(--background-secondary)] px-2 py-0.5 rounded-full">
                {resources.length}
              </span>
            </div>
            <ChevronDown
              className={cn(
                "h-4 w-4 text-[var(--text-tertiary)] transition-transform duration-200",
                isOpen && "rotate-180"
              )}
            />
          </button>
        </Collapsible.Trigger>

        {/* Content */}
        <Collapsible.Content className="data-[state=open]:animate-slideDown data-[state=closed]:animate-slideUp">
          <div className="divide-y divide-[var(--border-default)]">
            {resources.map((resource, index) => (
              <div key={index} className="p-4">
                {/* Resource Header */}
                <div className="flex items-start justify-between mb-3">
                  <div>
                    <h4 className="text-sm font-medium text-[var(--text-primary)]">
                      {resource.name}
                    </h4>
                    <p className="text-xs text-[var(--text-tertiary)] mt-0.5">
                      {resource.type}
                    </p>
                  </div>
                </div>

                {/* Configuration Details */}
                {Object.keys(resource.configuration).length > 0 && (
                  <div className="bg-[var(--background-tertiary)] rounded-lg p-3">
                    <h5 className="text-xs font-medium text-[var(--text-tertiary)] uppercase tracking-wider mb-2">
                      Configuration
                    </h5>
                    <div className="grid grid-cols-2 gap-x-4 gap-y-2">
                      {Object.entries(resource.configuration).map(([key, value]) => (
                        <div key={key} className="flex flex-col">
                          <span className="text-xs text-[var(--text-tertiary)]">
                            {formatConfigKey(key)}
                          </span>
                          <span className="text-sm text-[var(--text-primary)] font-mono">
                            {formatConfigValue(value)}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Empty configuration state */}
                {Object.keys(resource.configuration).length === 0 && (
                  <p className="text-xs text-[var(--text-tertiary)] italic">
                    No configuration details available
                  </p>
                )}
              </div>
            ))}
          </div>

          {/* Empty state */}
          {resources.length === 0 && (
            <div className="p-4 text-center">
              <p className="text-sm text-[var(--text-tertiary)]">
                No resources in this section
              </p>
            </div>
          )}
        </Collapsible.Content>
      </Collapsible.Root>
    </Card>
  );
}

ResourceSection.displayName = 'ResourceSection';
