'use client';

import * as React from 'react';
import { Input } from '@/components/ui/input';
import { Card } from '@/components/ui/card';
import type { WizardData } from '../ApplicationWizard';
import type { CreateEnvironmentData, ResourceConfig } from '@/types';
import { Server, Cpu, HardDrive } from 'lucide-react';

interface EnvironmentsStepProps {
  data: WizardData;
  errors: Record<string, string>;
  onUpdate: (updates: Partial<WizardData>) => void;
}

const AWS_REGIONS = [
  { value: 'us-east-1', label: 'US East (N. Virginia)' },
  { value: 'us-east-2', label: 'US East (Ohio)' },
  { value: 'us-west-1', label: 'US West (N. California)' },
  { value: 'us-west-2', label: 'US West (Oregon)' },
  { value: 'eu-west-1', label: 'EU (Ireland)' },
  { value: 'eu-west-2', label: 'EU (London)' },
  { value: 'eu-central-1', label: 'EU (Frankfurt)' },
  { value: 'ap-northeast-1', label: 'Asia Pacific (Tokyo)' },
  { value: 'ap-southeast-1', label: 'Asia Pacific (Singapore)' },
  { value: 'ap-southeast-2', label: 'Asia Pacific (Sydney)' },
];

const RESOURCE_PRESETS = [
  {
    name: 'Small',
    description: 'For low traffic apps',
    config: { vcpu: 1, memoryGb: 2, minReplicas: 1, maxReplicas: 2 },
  },
  {
    name: 'Medium',
    description: 'For standard workloads',
    config: { vcpu: 2, memoryGb: 4, minReplicas: 2, maxReplicas: 4 },
  },
  {
    name: 'Large',
    description: 'For high traffic apps',
    config: { vcpu: 4, memoryGb: 8, minReplicas: 3, maxReplicas: 10 },
  },
];

/**
 * Environment configuration step for application wizard
 * Defaults to Production environment only (Option C - simplified)
 * Requirements: 4.5
 */
export function EnvironmentsStep({ data, errors, onUpdate }: EnvironmentsStepProps) {
  const updateEnvironment = (index: number, updates: Partial<CreateEnvironmentData>) => {
    const newEnvironments = [...data.environments];
    newEnvironments[index] = { ...newEnvironments[index], ...updates };
    onUpdate({ environments: newEnvironments });
  };

  const updateResources = (index: number, resources: ResourceConfig) => {
    updateEnvironment(index, { desiredResources: resources });
  };

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)] mb-1">
            Production Environment
          </h2>
          <p className="text-sm text-[var(--text-secondary)]">
            Configure your production deployment settings
          </p>
        </div>
      </div>

      {errors.environments && (
        <p className="text-sm text-[var(--status-error)]" role="alert">
          {errors.environments}
        </p>
      )}

      {/* Environment Cards */}
      <div className="space-y-4">
        {data.environments.map((env, index) => (
          <EnvironmentCard
            key={index}
            environment={env}
            index={index}
            errors={errors}
            onUpdate={(updates) => updateEnvironment(index, updates)}
            onUpdateResources={(resources) => updateResources(index, resources)}
          />
        ))}
      </div>


    </div>
  );
}

function EnvironmentCard({
  environment,
  index,
  errors,
  onUpdate,
  onUpdateResources,
}: {
  environment: CreateEnvironmentData;
  index: number;
  errors: Record<string, string>;
  onUpdate: (updates: Partial<CreateEnvironmentData>) => void;
  onUpdateResources: (resources: ResourceConfig) => void;
}) {
  const [showAdvanced, setShowAdvanced] = React.useState(false);

  const selectedPreset = RESOURCE_PRESETS.find(
    (p) =>
      p.config.vcpu === environment.desiredResources.vcpu &&
      p.config.memoryGb === environment.desiredResources.memoryGb
  );

  return (
    <Card padding="none" className="overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between p-4 border-b border-[var(--border-default)] bg-[var(--background-tertiary)]">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-md bg-[var(--accent-blue)]/10 flex items-center justify-center">
            <Server className="h-4 w-4 text-[var(--accent-blue)]" />
          </div>
          <span className="text-sm font-medium text-[var(--text-primary)]">
            {environment.name || 'Production'}
          </span>
        </div>
      </div>

      {/* Content */}
      <div className="p-4 space-y-4">
        {/* Region Selection */}
        <div className="flex flex-col gap-1.5">
          <label className="text-sm font-medium text-[var(--text-secondary)]">
            AWS Region
          </label>
          <select
            value={environment.region}
            onChange={(e) => onUpdate({ region: e.target.value })}
            className={`
              flex h-10 w-full rounded-md border bg-[var(--background-secondary)] px-3 py-2 text-sm text-[var(--text-primary)] transition-colors
              focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-blue)]
              ${errors[`env_${index}_region`] ? 'border-[var(--status-error)]' : 'border-[var(--border-default)]'}
            `}
          >
            {AWS_REGIONS.map((region) => (
              <option key={region.value} value={region.value}>
                {region.label}
              </option>
            ))}
          </select>
        </div>

        {/* Resource Presets */}
        <div className="space-y-2">
          <label className="text-sm font-medium text-[var(--text-secondary)]">
            Resource Size
          </label>
          <div className="grid gap-2 sm:grid-cols-3">
            {RESOURCE_PRESETS.map((preset) => (
              <button
                key={preset.name}
                type="button"
                onClick={() => onUpdateResources(preset.config)}
                className={`
                  p-3 rounded-lg border text-left transition-all
                  ${
                    selectedPreset?.name === preset.name
                      ? 'border-[var(--accent-blue)] bg-[var(--accent-blue)]/5'
                      : 'border-[var(--border-default)] hover:border-[var(--border-hover)] bg-[var(--background-tertiary)]'
                  }
                `}
              >
                <p className="text-sm font-medium text-[var(--text-primary)]">
                  {preset.name}
                </p>
                <p className="text-xs text-[var(--text-tertiary)]">
                  {preset.description}
                </p>
                <div className="flex items-center gap-2 mt-2 text-xs text-[var(--text-secondary)]">
                  <span className="flex items-center gap-1">
                    <Cpu className="h-3 w-3" />
                    {preset.config.vcpu} vCPU
                  </span>
                  <span className="flex items-center gap-1">
                    <HardDrive className="h-3 w-3" />
                    {preset.config.memoryGb} GB
                  </span>
                </div>
              </button>
            ))}
          </div>
        </div>

        {/* Advanced Settings Toggle */}
        <button
          type="button"
          onClick={() => setShowAdvanced(!showAdvanced)}
          className="text-xs text-[var(--accent-blue)] hover:underline"
        >
          {showAdvanced ? 'Hide' : 'Show'} advanced settings
        </button>

        {/* Advanced Settings */}
        {showAdvanced && (
          <div className="grid gap-4 sm:grid-cols-2 pt-2 border-t border-[var(--border-default)]">
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-[var(--text-secondary)]">
                vCPU
              </label>
              <input
                type="number"
                min={1}
                max={16}
                value={environment.desiredResources.vcpu}
                onChange={(e) =>
                  onUpdateResources({
                    ...environment.desiredResources,
                    vcpu: parseInt(e.target.value) || 1,
                  })
                }
                className="flex h-9 w-full rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] px-3 py-1 text-sm text-[var(--text-primary)]"
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-[var(--text-secondary)]">
                Memory (GB)
              </label>
              <input
                type="number"
                min={1}
                max={64}
                value={environment.desiredResources.memoryGb}
                onChange={(e) =>
                  onUpdateResources({
                    ...environment.desiredResources,
                    memoryGb: parseInt(e.target.value) || 1,
                  })
                }
                className="flex h-9 w-full rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] px-3 py-1 text-sm text-[var(--text-primary)]"
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-[var(--text-secondary)]">
                Min Replicas
              </label>
              <input
                type="number"
                min={1}
                max={environment.desiredResources.maxReplicas}
                value={environment.desiredResources.minReplicas}
                onChange={(e) =>
                  onUpdateResources({
                    ...environment.desiredResources,
                    minReplicas: parseInt(e.target.value) || 1,
                  })
                }
                className="flex h-9 w-full rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] px-3 py-1 text-sm text-[var(--text-primary)]"
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-[var(--text-secondary)]">
                Max Replicas
              </label>
              <input
                type="number"
                min={environment.desiredResources.minReplicas}
                max={100}
                value={environment.desiredResources.maxReplicas}
                onChange={(e) =>
                  onUpdateResources({
                    ...environment.desiredResources,
                    maxReplicas: parseInt(e.target.value) || 1,
                  })
                }
                className="flex h-9 w-full rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] px-3 py-1 text-sm text-[var(--text-primary)]"
              />
            </div>
          </div>
        )}
      </div>
    </Card>
  );
}

EnvironmentsStep.displayName = 'EnvironmentsStep';
