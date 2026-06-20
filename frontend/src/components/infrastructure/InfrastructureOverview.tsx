'use client';

import * as React from 'react';
import { cn } from '@/lib/utils';
import type { ProvisionedResource, Environment } from '@/types';
import { ResourceCard } from './ResourceCard';
import { InfrastructureDiagram } from './InfrastructureDiagram';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { LayoutGrid, Network } from 'lucide-react';

export interface InfrastructureOverviewProps {
  environment: Environment;
  resources: ProvisionedResource[];
  onEdit: (resource: ProvisionedResource) => void;
  className?: string;
}

type ViewMode = 'grid' | 'diagram';

/**
 * Visual infrastructure overview with resource blocks.
 * Shows all AWS resources in a visual diagram/grid.
 * Features:
 * - Resource type icons (EC2, RDS, S3, Lambda, etc.)
 * - Connection lines showing relationships
 * - Click to expand details
 * - Edit button on each resource
 * - Real-time status indicators
 */
export function InfrastructureOverview({
  environment,
  resources,
  onEdit,
  className,
}: InfrastructureOverviewProps) {
  const [viewMode, setViewMode] = React.useState<ViewMode>('grid');
  const [expandedResourceId, setExpandedResourceId] = React.useState<string | null>(null);

  const handleExpand = (resourceId: string) => {
    setExpandedResourceId(expandedResourceId === resourceId ? null : resourceId);
  };

  // Group resources by type for grid view
  const groupedResources = React.useMemo(() => {
    const groups: Record<string, ProvisionedResource[]> = {};
    resources.forEach((resource) => {
      if (!groups[resource.resourceType]) {
        groups[resource.resourceType] = [];
      }
      groups[resource.resourceType].push(resource);
    });
    return groups;
  }, [resources]);

  // Calculate total cost
  const totalCost = React.useMemo(() => {
    return resources.reduce((sum, r) => sum + r.costPerMonth, 0);
  }, [resources]);

  return (
    <div className={cn('space-y-6', className)}>
      {/* Header with view toggle and summary */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-semibold text-[var(--text-primary)]">
            Infrastructure Overview
          </h2>
          <p className="text-sm text-[var(--text-secondary)]">
            {environment.name} • {environment.region} • {resources.length} resources • ${totalCost.toFixed(2)}/mo
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant={viewMode === 'grid' ? 'secondary' : 'ghost'}
            size="sm"
            onClick={() => setViewMode('grid')}
            aria-label="Grid view"
          >
            <LayoutGrid className="h-4 w-4" />
            Grid
          </Button>
          <Button
            variant={viewMode === 'diagram' ? 'secondary' : 'ghost'}
            size="sm"
            onClick={() => setViewMode('diagram')}
            aria-label="Diagram view"
          >
            <Network className="h-4 w-4" />
            Diagram
          </Button>
        </div>
      </div>

      {/* Empty state */}
      {resources.length === 0 && (
        <Card padding="lg" className="text-center">
          <div className="py-8">
            <Network className="mx-auto h-12 w-12 text-[var(--text-tertiary)]" />
            <h3 className="mt-4 text-lg font-medium text-[var(--text-primary)]">
              No resources provisioned
            </h3>
            <p className="mt-2 text-sm text-[var(--text-secondary)]">
              Deploy your application to provision infrastructure resources.
            </p>
          </div>
        </Card>
      )}

      {/* Grid View */}
      {viewMode === 'grid' && resources.length > 0 && (
        <div className="space-y-6">
          {Object.entries(groupedResources).map(([type, typeResources]) => (
            <div key={type}>
              <h3 className="mb-3 text-sm font-medium uppercase tracking-wider text-[var(--text-tertiary)]">
                {formatResourceType(type)} ({typeResources.length})
              </h3>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {typeResources.map((resource) => (
                  <ResourceCard
                    key={resource.resourceId}
                    resource={resource}
                    expanded={expandedResourceId === resource.resourceId}
                    onExpand={() => handleExpand(resource.resourceId)}
                    onEdit={() => onEdit(resource)}
                  />
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Diagram View */}
      {viewMode === 'diagram' && resources.length > 0 && (
        <InfrastructureDiagram
          resources={resources}
          selectedResourceId={expandedResourceId}
          onSelectResource={(id) => setExpandedResourceId(id)}
          onEditResource={(resource) => onEdit(resource)}
        />
      )}
    </div>
  );
}

/**
 * Format resource type for display
 */
function formatResourceType(type: string): string {
  const typeLabels: Record<string, string> = {
    ec2: 'EC2 Instances',
    rds: 'RDS Databases',
    s3: 'S3 Buckets',
    lambda: 'Lambda Functions',
    vpc: 'VPC Networks',
    security_group: 'Security Groups',
    load_balancer: 'Load Balancers',
  };
  return typeLabels[type] || type.replace(/_/g, ' ').toUpperCase();
}
