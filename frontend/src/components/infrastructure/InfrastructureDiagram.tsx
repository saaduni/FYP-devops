'use client';

import * as React from 'react';
import { cn } from '@/lib/utils';
import type { ProvisionedResource } from '@/types';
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
  Pencil,
  DollarSign,
} from 'lucide-react';

export interface InfrastructureDiagramProps {
  resources: ProvisionedResource[];
  selectedResourceId?: string | null;
  onSelectResource: (resourceId: string | null) => void;
  onEditResource: (resource: ProvisionedResource) => void;
  layout?: 'horizontal' | 'vertical' | 'auto';
  className?: string;
}

interface DiagramNode {
  resource: ProvisionedResource;
  x: number;
  y: number;
  layer: number;
}

interface Connection {
  from: string;
  to: string;
  type: 'network' | 'data' | 'security';
}

/**
 * Visual diagram of infrastructure topology.
 * Shows resources as nodes with connections.
 * Interactive: click to select, hover for details.
 */
export function InfrastructureDiagram({
  resources,
  selectedResourceId,
  onSelectResource,
  onEditResource,
  layout = 'auto',
  className,
}: InfrastructureDiagramProps) {
  const containerRef = React.useRef<HTMLDivElement>(null);
  const [hoveredResourceId, setHoveredResourceId] = React.useState<string | null>(null);
  const [dimensions, setDimensions] = React.useState({ width: 800, height: 600 });

  // Update dimensions on resize
  React.useEffect(() => {
    const updateDimensions = () => {
      if (containerRef.current) {
        setDimensions({
          width: containerRef.current.offsetWidth,
          height: Math.max(400, containerRef.current.offsetHeight),
        });
      }
    };

    updateDimensions();
    window.addEventListener('resize', updateDimensions);
    return () => window.removeEventListener('resize', updateDimensions);
  }, []);

  // Calculate node positions
  const { nodes, connections } = React.useMemo(() => {
    return calculateLayout(resources, dimensions, layout);
  }, [resources, dimensions, layout]);

  const selectedResource = resources.find((r) => r.resourceId === selectedResourceId);
  const hoveredResource = resources.find((r) => r.resourceId === hoveredResourceId);

  return (
    <div
      ref={containerRef}
      className={cn(
        'relative min-h-[400px] rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)]',
        className
      )}
    >
      {/* SVG for connections */}
      <svg
        className="absolute inset-0 h-full w-full"
        style={{ pointerEvents: 'none' }}
      >
        <defs>
          <marker
            id="arrowhead"
            markerWidth="10"
            markerHeight="7"
            refX="9"
            refY="3.5"
            orient="auto"
          >
            <polygon
              points="0 0, 10 3.5, 0 7"
              fill="var(--border-hover)"
            />
          </marker>
        </defs>
        {connections.map((conn, index) => {
          const fromNode = nodes.find((n) => n.resource.resourceId === conn.from);
          const toNode = nodes.find((n) => n.resource.resourceId === conn.to);
          if (!fromNode || !toNode) return null;

          const isHighlighted =
            selectedResourceId === conn.from ||
            selectedResourceId === conn.to ||
            hoveredResourceId === conn.from ||
            hoveredResourceId === conn.to;

          return (
            <line
              key={`${conn.from}-${conn.to}-${index}`}
              x1={fromNode.x + 60}
              y1={fromNode.y + 40}
              x2={toNode.x + 60}
              y2={toNode.y + 40}
              stroke={isHighlighted ? 'var(--accent-blue)' : 'var(--border-default)'}
              strokeWidth={isHighlighted ? 2 : 1}
              strokeDasharray={conn.type === 'security' ? '4 4' : undefined}
              markerEnd="url(#arrowhead)"
              className="transition-all duration-200"
            />
          );
        })}
      </svg>

      {/* Resource nodes */}
      {nodes.map((node) => {
        const Icon = getResourceIcon(node.resource.resourceType);
        const isSelected = selectedResourceId === node.resource.resourceId;
        const isHovered = hoveredResourceId === node.resource.resourceId;
        const statusVariant = getStatusVariant(node.resource.status);

        return (
          <div
            key={node.resource.resourceId}
            className={cn(
              'absolute flex cursor-pointer flex-col items-center transition-all duration-200',
              (isSelected || isHovered) && 'z-10'
            )}
            style={{
              left: node.x,
              top: node.y,
              width: 120,
            }}
            onClick={() => onSelectResource(isSelected ? null : node.resource.resourceId)}
            onMouseEnter={() => setHoveredResourceId(node.resource.resourceId)}
            onMouseLeave={() => setHoveredResourceId(null)}
          >
            {/* Node icon */}
            <div
              className={cn(
                'flex h-16 w-16 items-center justify-center rounded-xl border-2 transition-all duration-200',
                getResourceIconBg(node.resource.resourceType),
                isSelected
                  ? 'border-[var(--accent-blue)] ring-2 ring-[var(--accent-blue)]/30'
                  : isHovered
                  ? 'border-[var(--border-hover)]'
                  : 'border-transparent'
              )}
            >
              <Icon className="h-8 w-8 text-white" />
            </div>

            {/* Node label */}
            <div className="mt-2 text-center">
              <p
                className={cn(
                  'truncate text-sm font-medium',
                  isSelected || isHovered
                    ? 'text-[var(--text-primary)]'
                    : 'text-[var(--text-secondary)]'
                )}
                style={{ maxWidth: 120 }}
              >
                {node.resource.name}
              </p>
              <Badge variant={statusVariant} className="mt-1 scale-90">
                {formatStatus(node.resource.status)}
              </Badge>
            </div>
          </div>
        );
      })}

      {/* Tooltip / Details panel */}
      {(selectedResource || hoveredResource) && (
        <div
          className={cn(
            'absolute right-4 top-4 w-64 rounded-lg border border-[var(--border-default)] bg-[var(--background-tertiary)] p-4 shadow-lg',
            'animate-in fade-in slide-in-from-right-2 duration-200'
          )}
        >
          <ResourceTooltip
            resource={selectedResource || hoveredResource!}
            onEdit={() => onEditResource(selectedResource || hoveredResource!)}
          />
        </div>
      )}

      {/* Legend */}
      <div className="absolute bottom-4 left-4 flex items-center gap-4 text-xs text-[var(--text-tertiary)]">
        <div className="flex items-center gap-1">
          <div className="h-0.5 w-4 bg-[var(--border-default)]" />
          <span>Network</span>
        </div>
        <div className="flex items-center gap-1">
          <div className="h-0.5 w-4 border-t border-dashed border-[var(--border-default)]" />
          <span>Security</span>
        </div>
      </div>
    </div>
  );
}

/**
 * Resource tooltip component
 */
function ResourceTooltip({
  resource,
  onEdit,
}: {
  resource: ProvisionedResource;
  onEdit: () => void;
}) {
  const Icon = getResourceIcon(resource.resourceType);
  const configSummary = getConfigSummary(resource);

  return (
    <div>
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-2">
          <div
            className={cn(
              'flex h-8 w-8 items-center justify-center rounded-lg',
              getResourceIconBg(resource.resourceType)
            )}
          >
            <Icon className="h-4 w-4 text-white" />
          </div>
          <div>
            <h4 className="font-medium text-[var(--text-primary)]">
              {resource.name}
            </h4>
            <p className="text-xs text-[var(--text-secondary)]">
              {formatResourceType(resource.resourceType)}
            </p>
          </div>
        </div>
        <Button
          variant="ghost"
          size="sm"
          onClick={onEdit}
          aria-label={`Edit ${resource.name}`}
        >
          <Pencil className="h-3 w-3" />
        </Button>
      </div>

      {configSummary && (
        <p className="mt-3 text-sm text-[var(--text-tertiary)]">
          {configSummary}
        </p>
      )}

      <div className="mt-3 flex items-center gap-1 text-sm text-[var(--text-secondary)]">
        <DollarSign className="h-3 w-3" />
        <span>${resource.costPerMonth.toFixed(2)}/mo</span>
      </div>
    </div>
  );
}

/**
 * Calculate layout positions for nodes
 */
function calculateLayout(
  resources: ProvisionedResource[],
  dimensions: { width: number; height: number },
  layout: 'horizontal' | 'vertical' | 'auto'
): { nodes: DiagramNode[]; connections: Connection[] } {
  const nodes: DiagramNode[] = [];
  const connections: Connection[] = [];

  // Define layer order for resource types
  const layerOrder: Record<ProvisionedResource['resourceType'], number> = {
    load_balancer: 0,
    vpc: 1,
    security_group: 1,
    ec2: 2,
    lambda: 2,
    rds: 3,
    s3: 3,
  };

  // Group resources by layer
  const layers: Map<number, ProvisionedResource[]> = new Map();
  resources.forEach((resource) => {
    const layer = layerOrder[resource.resourceType] ?? 2;
    if (!layers.has(layer)) {
      layers.set(layer, []);
    }
    layers.get(layer)!.push(resource);
  });

  // Calculate positions
  const sortedLayers = Array.from(layers.entries()).sort((a, b) => a[0] - b[0]);
  const effectiveLayout = layout === 'auto' 
    ? (dimensions.width > dimensions.height ? 'horizontal' : 'vertical')
    : layout;

  const padding = 40;
  const nodeWidth = 120;
  const nodeHeight = 100;

  sortedLayers.forEach(([layerIndex, layerResources], layerPosition) => {
    const layerCount = sortedLayers.length;
    const resourceCount = layerResources.length;

    layerResources.forEach((resource, resourceIndex) => {
      let x: number, y: number;

      if (effectiveLayout === 'horizontal') {
        const layerWidth = (dimensions.width - padding * 2) / layerCount;
        const resourceHeight = (dimensions.height - padding * 2) / Math.max(resourceCount, 1);
        x = padding + layerPosition * layerWidth + (layerWidth - nodeWidth) / 2;
        y = padding + resourceIndex * resourceHeight + (resourceHeight - nodeHeight) / 2;
      } else {
        const layerHeight = (dimensions.height - padding * 2) / layerCount;
        const resourceWidth = (dimensions.width - padding * 2) / Math.max(resourceCount, 1);
        x = padding + resourceIndex * resourceWidth + (resourceWidth - nodeWidth) / 2;
        y = padding + layerPosition * layerHeight + (layerHeight - nodeHeight) / 2;
      }

      nodes.push({
        resource,
        x,
        y,
        layer: layerIndex,
      });
    });
  });

  // Generate connections based on resource relationships
  const vpcResources = resources.filter((r) => r.resourceType === 'vpc');
  const sgResources = resources.filter((r) => r.resourceType === 'security_group');
  const lbResources = resources.filter((r) => r.resourceType === 'load_balancer');
  const computeResources = resources.filter((r) => 
    r.resourceType === 'ec2' || r.resourceType === 'lambda'
  );
  const dataResources = resources.filter((r) => 
    r.resourceType === 'rds' || r.resourceType === 's3'
  );

  // LB -> Compute connections
  lbResources.forEach((lb) => {
    computeResources.forEach((compute) => {
      connections.push({
        from: lb.resourceId,
        to: compute.resourceId,
        type: 'network',
      });
    });
  });

  // Compute -> Data connections
  computeResources.forEach((compute) => {
    dataResources.forEach((data) => {
      connections.push({
        from: compute.resourceId,
        to: data.resourceId,
        type: 'data',
      });
    });
  });

  // Security group connections (dashed)
  sgResources.forEach((sg) => {
    computeResources.forEach((compute) => {
      connections.push({
        from: sg.resourceId,
        to: compute.resourceId,
        type: 'security',
      });
    });
  });

  return { nodes, connections };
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
      return `${config.storageClass || 'Standard'}`;
    case 'lambda':
      return `${config.runtime || 'nodejs18.x'} • ${config.memory || 128}MB`;
    case 'vpc':
      return `${config.cidrBlock || '10.0.0.0/16'}`;
    case 'security_group':
      return `${config.inboundRules || 0} inbound rules`;
    case 'load_balancer':
      return `${config.type || 'Application'} LB`;
    default:
      return null;
  }
}
