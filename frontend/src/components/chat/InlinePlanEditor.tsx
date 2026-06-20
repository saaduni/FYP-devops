'use client';

import React, { useState, useMemo } from 'react';
import {
  Edit3,
  DollarSign,
  Server,
  Database,
  HardDrive,
  Check,
  X,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import type { DeploymentPlan, PlanModification, PlanResource } from '@/types';

interface InlinePlanEditorProps {
  plan: DeploymentPlan;
  onModify: (changes: PlanModification[]) => void;
  onApprove: () => void;
  onDiscard: () => void;
  className?: string;
}

/**
 * Inline plan editor within chat.
 * Allows quick modifications without leaving chat.
 * Shows real-time cost impact.
 * Requirements: 16.6
 */
export function InlinePlanEditor({
  plan,
  onModify,
  onApprove,
  onDiscard,
  className,
}: InlinePlanEditorProps) {
  const [modifications, setModifications] = useState<PlanModification[]>([]);
  const [expandedResources, setExpandedResources] = useState<Set<string>>(new Set());

  // Calculate cost impact from modifications
  const costImpact = useMemo(() => {
    // Simplified cost calculation - in real app would call API
    let impact = 0;
    for (const mod of modifications) {
      if (mod.field === 'instanceType') {
        // Rough estimate based on instance size changes
        const oldSize = getInstanceSize(mod.oldValue as string);
        const newSize = getInstanceSize(mod.newValue as string);
        impact += (newSize - oldSize) * 50; // $50 per size tier
      }
    }
    return impact;
  }, [modifications]);

  const newEstimatedCost = plan.costEstimateUsd + costImpact;

  const toggleResource = (resourceId: string) => {
    setExpandedResources((prev) => {
      const next = new Set(prev);
      if (next.has(resourceId)) {
        next.delete(resourceId);
      } else {
        next.add(resourceId);
      }
      return next;
    });
  };

  const handleModification = (mod: PlanModification) => {
    setModifications((prev) => {
      // Replace existing modification for same resource/field
      const filtered = prev.filter(
        (m) => !(m.resourceId === mod.resourceId && m.field === mod.field)
      );
      // Only add if value actually changed
      if (mod.oldValue !== mod.newValue) {
        return [...filtered, mod];
      }
      return filtered;
    });
  };

  const handleApply = () => {
    if (modifications.length > 0) {
      onModify(modifications);
    }
    onApprove();
  };

  return (
    <div
      className={cn(
        'rounded-lg border border-[var(--border-default)] overflow-hidden',
        'bg-[var(--background-secondary)]',
        className
      )}
    >
      {/* Header */}
      <div className="px-4 py-3 border-b border-[var(--border-default)] bg-[var(--background-tertiary)]">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Edit3 className="h-4 w-4 text-[var(--accent-purple)]" />
            <span className="text-sm font-medium text-[var(--text-primary)]">
              Edit Plan
            </span>
          </div>
          {modifications.length > 0 && (
            <span className="text-xs text-[var(--status-warning)]">
              {modifications.length} change{modifications.length > 1 ? 's' : ''}
            </span>
          )}
        </div>
      </div>

      {/* Cost impact preview */}
      <div className="px-4 py-3 border-b border-[var(--border-default)]">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <DollarSign className="h-4 w-4 text-[var(--status-success)]" />
            <span className="text-sm text-[var(--text-secondary)]">
              Estimated Cost
            </span>
          </div>
          <div className="text-right">
            <span className="text-lg font-semibold text-[var(--text-primary)]">
              ${newEstimatedCost.toFixed(2)}
            </span>
            {costImpact !== 0 && (
              <span
                className={cn(
                  'ml-2 text-sm',
                  costImpact > 0
                    ? 'text-[var(--status-error)]'
                    : 'text-[var(--status-success)]'
                )}
              >
                {costImpact > 0 ? '+' : ''}${costImpact.toFixed(2)}
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Editable resources */}
      <div className="divide-y divide-[var(--border-default)]">
        {plan.planSpec?.resources?.map((resource) => (
          <ResourceEditor
            key={resource.name}
            resource={resource}
            isExpanded={expandedResources.has(resource.name)}
            onToggle={() => toggleResource(resource.name)}
            onModify={handleModification}
            modifications={modifications.filter((m) => m.resourceId === resource.name)}
          />
        ))}
      </div>

      {/* Actions */}
      <div className="px-4 py-3 border-t border-[var(--border-default)] bg-[var(--background-tertiary)]">
        <div className="flex items-center gap-2">
          <Button
            variant="ghost"
            size="sm"
            onClick={onDiscard}
            className="flex-1"
          >
            <X className="h-3 w-3 mr-1" />
            Discard
          </Button>
          <Button
            variant="primary"
            size="sm"
            onClick={handleApply}
            className="flex-1"
          >
            <Check className="h-3 w-3 mr-1" />
            Apply & Approve
          </Button>
        </div>
      </div>
    </div>
  );
}


interface ResourceEditorProps {
  resource: PlanResource;
  isExpanded: boolean;
  onToggle: () => void;
  onModify: (mod: PlanModification) => void;
  modifications: PlanModification[];
}

/**
 * Individual resource editor
 */
function ResourceEditor({
  resource,
  isExpanded,
  onToggle,
  onModify,
  modifications,
}: ResourceEditorProps) {
  const iconType = resource.type;
  const hasChanges = modifications.length > 0;

  // Render the appropriate icon based on resource type
  const renderIcon = () => {
    const lowerType = iconType.toLowerCase();
    const iconClass = "h-4 w-4 text-[var(--text-tertiary)]";
    if (lowerType.includes('ec2') || lowerType.includes('lambda')) {
      return <Server className={iconClass} />;
    }
    if (lowerType.includes('rds') || lowerType.includes('dynamodb')) {
      return <Database className={iconClass} />;
    }
    if (lowerType.includes('s3') || lowerType.includes('ebs')) {
      return <HardDrive className={iconClass} />;
    }
    return <Server className={iconClass} />;
  };

  return (
    <div className="px-4 py-3">
      {/* Resource header */}
      <button
        onClick={onToggle}
        className="w-full flex items-center justify-between"
      >
        <div className="flex items-center gap-2">
          {renderIcon()}
          <span className="text-sm text-[var(--text-primary)]">{resource.name}</span>
          {hasChanges && (
            <span className="w-2 h-2 rounded-full bg-[var(--status-warning)]" />
          )}
        </div>
        {isExpanded ? (
          <ChevronUp className="h-4 w-4 text-[var(--text-tertiary)]" />
        ) : (
          <ChevronDown className="h-4 w-4 text-[var(--text-tertiary)]" />
        )}
      </button>

      {/* Expanded editor */}
      {isExpanded && (
        <div className="mt-3 space-y-3 pl-6">
          {/* Instance type selector for EC2 */}
          {resource.type.toLowerCase().includes('ec2') && (
            <InstanceTypeSelector
              resourceId={resource.name}
              currentValue={resource.configuration.instanceType as string || 't3.micro'}
              onModify={onModify}
            />
          )}

          {/* Storage size for RDS/S3 */}
          {(resource.type.toLowerCase().includes('rds') ||
            resource.type.toLowerCase().includes('s3')) && (
            <StorageSizeEditor
              resourceId={resource.name}
              currentValue={resource.configuration.storageGb as number || 20}
              onModify={onModify}
            />
          )}

          {/* Region selector */}
          <RegionSelector
            resourceId={resource.name}
            currentValue={resource.configuration.region as string || 'us-east-1'}
            onModify={onModify}
          />
        </div>
      )}
    </div>
  );
}

/**
 * Instance type selector
 */
function InstanceTypeSelector({
  resourceId,
  currentValue,
  onModify,
}: {
  resourceId: string;
  currentValue: string;
  onModify: (mod: PlanModification) => void;
}) {
  const instanceTypes = [
    't3.micro',
    't3.small',
    't3.medium',
    't3.large',
    't3.xlarge',
    'm5.large',
    'm5.xlarge',
  ];

  return (
    <div>
      <label className="text-xs text-[var(--text-tertiary)] mb-1 block">
        Instance Type
      </label>
      <select
        value={currentValue}
        onChange={(e) =>
          onModify({
            resourceId,
            field: 'instanceType',
            oldValue: currentValue,
            newValue: e.target.value,
          })
        }
        className="w-full px-3 py-2 text-sm rounded-md bg-[var(--background-primary)] border border-[var(--border-default)] text-[var(--text-primary)] focus:outline-none focus:border-[var(--accent-blue)]"
      >
        {instanceTypes.map((type) => (
          <option key={type} value={type}>
            {type}
          </option>
        ))}
      </select>
    </div>
  );
}

/**
 * Storage size editor
 */
function StorageSizeEditor({
  resourceId,
  currentValue,
  onModify,
}: {
  resourceId: string;
  currentValue: number;
  onModify: (mod: PlanModification) => void;
}) {
  return (
    <div>
      <label className="text-xs text-[var(--text-tertiary)] mb-1 block">
        Storage (GB)
      </label>
      <Input
        type="number"
        value={currentValue}
        onChange={(e) =>
          onModify({
            resourceId,
            field: 'storageGb',
            oldValue: currentValue,
            newValue: parseInt(e.target.value) || currentValue,
          })
        }
        className="w-full"
      />
    </div>
  );
}

/**
 * Region selector
 */
function RegionSelector({
  resourceId,
  currentValue,
  onModify,
}: {
  resourceId: string;
  currentValue: string;
  onModify: (mod: PlanModification) => void;
}) {
  const regions = [
    'us-east-1',
    'us-east-2',
    'us-west-1',
    'us-west-2',
    'eu-west-1',
    'eu-central-1',
    'ap-southeast-1',
    'ap-northeast-1',
  ];

  return (
    <div>
      <label className="text-xs text-[var(--text-tertiary)] mb-1 block">
        Region
      </label>
      <select
        value={currentValue}
        onChange={(e) =>
          onModify({
            resourceId,
            field: 'region',
            oldValue: currentValue,
            newValue: e.target.value,
          })
        }
        className="w-full px-3 py-2 text-sm rounded-md bg-[var(--background-primary)] border border-[var(--border-default)] text-[var(--text-primary)] focus:outline-none focus:border-[var(--accent-blue)]"
      >
        {regions.map((region) => (
          <option key={region} value={region}>
            {region}
          </option>
        ))}
      </select>
    </div>
  );
}

/**
 * Get instance size tier for cost calculation
 */
function getInstanceSize(instanceType: string): number {
  const sizes: Record<string, number> = {
    'micro': 1,
    'small': 2,
    'medium': 3,
    'large': 4,
    'xlarge': 5,
    '2xlarge': 6,
    '4xlarge': 7,
  };

  for (const [size, tier] of Object.entries(sizes)) {
    if (instanceType.includes(size)) {
      return tier;
    }
  }
  return 1;
}

export default InlinePlanEditor;
