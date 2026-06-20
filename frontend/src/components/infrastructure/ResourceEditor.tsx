'use client';

import * as React from 'react';
import { cn } from '@/lib/utils';
import type { ProvisionedResource, ResourceChanges } from '@/types';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import {
  Server,
  Database,
  HardDrive,
  Zap,
  Network,
  Shield,
  Globe,
  X,
  Save,
  AlertTriangle,
  DollarSign,
  ArrowRight,
} from 'lucide-react';

export interface ResourceEditorProps {
  resource: ProvisionedResource;
  onSave: (changes: ResourceChanges) => void;
  onCancel: () => void;
  className?: string;
}

interface EditableField {
  key: string;
  label: string;
  type: 'text' | 'number' | 'select';
  options?: { value: string; label: string; costImpact?: number }[];
  costPerUnit?: number;
}

/**
 * Inline resource editor for quick modifications.
 * Features:
 * - Form fields for editable properties
 * - Real-time cost impact preview
 * - Validation with helpful messages
 * - "Apply Changes" generates new deployment plan
 */
export function ResourceEditor({
  resource,
  onSave,
  onCancel,
  className,
}: ResourceEditorProps) {
  const [formData, setFormData] = React.useState<Record<string, unknown>>(
    () => ({ ...resource.configuration })
  );
  const [errors, setErrors] = React.useState<Record<string, string>>({});
  const [isSaving, setIsSaving] = React.useState(false);

  const Icon = getResourceIcon(resource.resourceType);
  const editableFields = getEditableFields(resource.resourceType);
  
  // Calculate cost impact
  const costImpact = React.useMemo(() => {
    return calculateCostImpact(resource, formData);
  }, [resource, formData]);

  const hasChanges = React.useMemo(() => {
    return Object.keys(formData).some(
      (key) => formData[key] !== resource.configuration[key]
    );
  }, [formData, resource.configuration]);

  const handleFieldChange = (key: string, value: unknown) => {
    setFormData((prev) => ({ ...prev, [key]: value }));
    // Clear error when field is modified
    if (errors[key]) {
      setErrors((prev) => {
        const next = { ...prev };
        delete next[key];
        return next;
      });
    }
  };

  const handleSave = async () => {
    // Validate fields
    const newErrors: Record<string, string> = {};
    editableFields.forEach((field) => {
      const value = formData[field.key];
      if (field.type === 'number' && typeof value === 'number' && value < 0) {
        newErrors[field.key] = 'Value must be positive';
      }
    });

    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors);
      return;
    }

    setIsSaving(true);
    try {
      const changes: ResourceChanges = {
        resourceId: resource.resourceId,
        changes: formData,
      };
      await onSave(changes);
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <Card padding="none" className={cn('overflow-hidden', className)}>
      {/* Header */}
      <div className="flex items-center justify-between border-b border-[var(--border-default)] bg-[var(--background-tertiary)] p-4">
        <div className="flex items-center gap-3">
          <div
            className={cn(
              'flex h-10 w-10 items-center justify-center rounded-lg',
              getResourceIconBg(resource.resourceType)
            )}
          >
            <Icon className="h-5 w-5 text-white" />
          </div>
          <div>
            <h3 className="font-medium text-[var(--text-primary)]">
              Edit {resource.name}
            </h3>
            <p className="text-sm text-[var(--text-secondary)]">
              {formatResourceType(resource.resourceType)}
            </p>
          </div>
        </div>
        <Button
          variant="ghost"
          size="icon"
          onClick={onCancel}
          aria-label="Close editor"
        >
          <X className="h-4 w-4" />
        </Button>
      </div>

      {/* Form fields */}
      <div className="p-4">
        <div className="space-y-4">
          {editableFields.map((field) => (
            <div key={field.key}>
              {field.type === 'select' ? (
                <div className="flex flex-col gap-1.5">
                  <label
                    htmlFor={field.key}
                    className="text-sm font-medium text-[var(--text-secondary)]"
                  >
                    {field.label}
                  </label>
                  <select
                    id={field.key}
                    value={String(formData[field.key] || '')}
                    onChange={(e) => handleFieldChange(field.key, e.target.value)}
                    className={cn(
                      'flex h-10 w-full rounded-md border bg-[var(--background-secondary)] px-3 py-2 text-sm text-[var(--text-primary)]',
                      'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-offset-[var(--background-primary)]',
                      errors[field.key]
                        ? 'border-[var(--status-error)] focus-visible:ring-[var(--status-error)]'
                        : 'border-[var(--border-default)] focus-visible:ring-[var(--accent-blue)]'
                    )}
                  >
                    {field.options?.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                        {option.costImpact !== undefined && ` (+$${option.costImpact}/mo)`}
                      </option>
                    ))}
                  </select>
                  {errors[field.key] && (
                    <p className="text-sm text-[var(--status-error)]">
                      {errors[field.key]}
                    </p>
                  )}
                </div>
              ) : (
                <Input
                  id={field.key}
                  label={field.label}
                  type={field.type}
                  value={String(formData[field.key] || '')}
                  onChange={(e) =>
                    handleFieldChange(
                      field.key,
                      field.type === 'number' ? Number(e.target.value) : e.target.value
                    )
                  }
                  error={errors[field.key]}
                />
              )}
            </div>
          ))}
        </div>

        {/* Cost impact preview */}
        {hasChanges && (
          <div className="mt-6 rounded-lg border border-[var(--border-default)] bg-[var(--background-tertiary)] p-4">
            <div className="flex items-center gap-2 text-sm font-medium text-[var(--text-primary)]">
              <DollarSign className="h-4 w-4" />
              Cost Impact Preview
            </div>
            <div className="mt-3 flex items-center gap-3">
              <span className="text-lg text-[var(--text-secondary)]">
                ${resource.costPerMonth.toFixed(2)}
              </span>
              <ArrowRight className="h-4 w-4 text-[var(--text-tertiary)]" />
              <span
                className={cn(
                  'text-lg font-medium',
                  costImpact.newCost > resource.costPerMonth
                    ? 'text-[var(--status-warning)]'
                    : costImpact.newCost < resource.costPerMonth
                    ? 'text-[var(--status-success)]'
                    : 'text-[var(--text-primary)]'
                )}
              >
                ${costImpact.newCost.toFixed(2)}
              </span>
              {costImpact.difference !== 0 && (
                <Badge
                  variant={costImpact.difference > 0 ? 'warning' : 'success'}
                >
                  {costImpact.difference > 0 ? '+' : ''}
                  ${costImpact.difference.toFixed(2)}/mo
                </Badge>
              )}
            </div>
          </div>
        )}

        {/* Warning message */}
        {hasChanges && (
          <div className="mt-4 flex items-start gap-2 rounded-lg border border-[var(--status-warning)]/20 bg-[var(--status-warning)]/10 p-3">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--status-warning)]" />
            <p className="text-sm text-[var(--text-secondary)]">
              Saving changes will generate a new deployment plan for approval.
              The changes will not be applied until the plan is approved.
            </p>
          </div>
        )}
      </div>

      {/* Footer actions */}
      <div className="flex items-center justify-end gap-3 border-t border-[var(--border-default)] bg-[var(--background-tertiary)] p-4">
        <Button variant="ghost" onClick={onCancel} disabled={isSaving}>
          Cancel
        </Button>
        <Button
          variant="primary"
          onClick={handleSave}
          disabled={!hasChanges || isSaving}
          loading={isSaving}
        >
          <Save className="h-4 w-4" />
          Apply Changes
        </Button>
      </div>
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
 * Get editable fields based on resource type
 */
function getEditableFields(type: ProvisionedResource['resourceType']): EditableField[] {
  const fieldsByType: Record<ProvisionedResource['resourceType'], EditableField[]> = {
    ec2: [
      {
        key: 'instanceType',
        label: 'Instance Type',
        type: 'select',
        options: [
          { value: 't3.micro', label: 't3.micro (1 vCPU, 1GB)', costImpact: 0 },
          { value: 't3.small', label: 't3.small (2 vCPU, 2GB)', costImpact: 8 },
          { value: 't3.medium', label: 't3.medium (2 vCPU, 4GB)', costImpact: 16 },
          { value: 't3.large', label: 't3.large (2 vCPU, 8GB)', costImpact: 32 },
          { value: 't3.xlarge', label: 't3.xlarge (4 vCPU, 16GB)', costImpact: 64 },
        ],
      },
      { key: 'storage', label: 'Storage (GB)', type: 'number', costPerUnit: 0.1 },
    ],
    rds: [
      {
        key: 'instanceClass',
        label: 'Instance Class',
        type: 'select',
        options: [
          { value: 'db.t3.micro', label: 'db.t3.micro', costImpact: 0 },
          { value: 'db.t3.small', label: 'db.t3.small', costImpact: 15 },
          { value: 'db.t3.medium', label: 'db.t3.medium', costImpact: 30 },
          { value: 'db.t3.large', label: 'db.t3.large', costImpact: 60 },
        ],
      },
      { key: 'allocatedStorage', label: 'Storage (GB)', type: 'number', costPerUnit: 0.115 },
    ],
    s3: [
      {
        key: 'storageClass',
        label: 'Storage Class',
        type: 'select',
        options: [
          { value: 'STANDARD', label: 'Standard', costImpact: 0 },
          { value: 'STANDARD_IA', label: 'Standard-IA', costImpact: -5 },
          { value: 'GLACIER', label: 'Glacier', costImpact: -10 },
        ],
      },
    ],
    lambda: [
      {
        key: 'memory',
        label: 'Memory (MB)',
        type: 'select',
        options: [
          { value: '128', label: '128 MB', costImpact: 0 },
          { value: '256', label: '256 MB', costImpact: 2 },
          { value: '512', label: '512 MB', costImpact: 5 },
          { value: '1024', label: '1024 MB', costImpact: 10 },
          { value: '2048', label: '2048 MB', costImpact: 20 },
        ],
      },
      { key: 'timeout', label: 'Timeout (seconds)', type: 'number' },
    ],
    vpc: [
      { key: 'cidrBlock', label: 'CIDR Block', type: 'text' },
    ],
    security_group: [
      { key: 'description', label: 'Description', type: 'text' },
    ],
    load_balancer: [
      {
        key: 'type',
        label: 'Load Balancer Type',
        type: 'select',
        options: [
          { value: 'application', label: 'Application (ALB)', costImpact: 0 },
          { value: 'network', label: 'Network (NLB)', costImpact: 5 },
        ],
      },
    ],
  };

  return fieldsByType[type] || [];
}

/**
 * Calculate cost impact of changes
 */
function calculateCostImpact(
  resource: ProvisionedResource,
  formData: Record<string, unknown>
): { newCost: number; difference: number } {
  let newCost = resource.costPerMonth;
  const fields = getEditableFields(resource.resourceType);

  fields.forEach((field) => {
    const oldValue = resource.configuration[field.key];
    const newValue = formData[field.key];

    if (oldValue !== newValue) {
      if (field.options) {
        const oldOption = field.options.find((o) => o.value === String(oldValue));
        const newOption = field.options.find((o) => o.value === String(newValue));
        const oldImpact = oldOption?.costImpact || 0;
        const newImpact = newOption?.costImpact || 0;
        newCost += newImpact - oldImpact;
      } else if (field.costPerUnit && typeof newValue === 'number' && typeof oldValue === 'number') {
        newCost += (newValue - oldValue) * field.costPerUnit;
      }
    }
  });

  return {
    newCost: Math.max(0, newCost),
    difference: newCost - resource.costPerMonth,
  };
}
