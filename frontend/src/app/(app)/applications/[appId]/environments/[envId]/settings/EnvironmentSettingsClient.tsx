'use client';

import * as React from 'react';
import { useRouter } from 'next/navigation';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import type { Application, Environment, ResourceConfig } from '@/types';
import {
  Server,
  MapPin,
  Cpu,
  HardDrive,
  Layers,
  Sparkles,
  Save,
  RotateCcw,
  AlertCircle,
  CheckCircle2,
} from 'lucide-react';

interface EnvironmentSettingsClientProps {
  application: Application;
  environment: Environment;
}

const REGIONS = [
  { value: 'us-east-1', label: 'US East (N. Virginia)' },
  { value: 'us-west-2', label: 'US West (Oregon)' },
  { value: 'eu-west-1', label: 'Europe (Ireland)' },
  { value: 'eu-central-1', label: 'Europe (Frankfurt)' },
  { value: 'ap-southeast-1', label: 'Asia Pacific (Singapore)' },
  { value: 'ap-northeast-1', label: 'Asia Pacific (Tokyo)' },
];

const VCPU_OPTIONS = [0.25, 0.5, 1, 2, 4, 8, 16];
const MEMORY_OPTIONS = [0.5, 1, 2, 4, 8, 16, 32];

export function EnvironmentSettingsClient({
  application,
  environment,
}: EnvironmentSettingsClientProps) {
  const router = useRouter();
  const [isSaving, setIsSaving] = React.useState(false);
  const [isAILoading, setIsAILoading] = React.useState(false);
  const [saveStatus, setSaveStatus] = React.useState<'idle' | 'success' | 'error'>('idle');
  const [hasChanges, setHasChanges] = React.useState(false);

  // Form state
  const [config, setConfig] = React.useState<ResourceConfig>({
    ...environment.desiredResources,
  });
  const [region, setRegion] = React.useState(environment.region);
  const [envName, setEnvName] = React.useState(environment.name);

  // Track original values for reset
  const originalConfig = React.useRef({
    ...environment.desiredResources,
    region: environment.region,
    name: environment.name,
  });

  // Check for changes
  React.useEffect(() => {
    const changed =
      config.vcpu !== originalConfig.current.vcpu ||
      config.memoryGb !== originalConfig.current.memoryGb ||
      config.minReplicas !== originalConfig.current.minReplicas ||
      config.maxReplicas !== originalConfig.current.maxReplicas ||
      region !== originalConfig.current.region ||
      envName !== originalConfig.current.name;
    setHasChanges(changed);
  }, [config, region, envName]);

  const handleReset = () => {
    setConfig({ ...environment.desiredResources });
    setRegion(environment.region);
    setEnvName(environment.name);
    setSaveStatus('idle');
  };

  const handleSave = async () => {
    setIsSaving(true);
    setSaveStatus('idle');

    try {
      // Simulate API call
      await new Promise((resolve) => setTimeout(resolve, 1500));
      
      // Update original values after successful save
      originalConfig.current = {
        ...config,
        region,
        name: envName,
      };
      
      setSaveStatus('success');
      setHasChanges(false);
      
      // Clear success message after 3 seconds
      setTimeout(() => setSaveStatus('idle'), 3000);
    } catch (error) {
      setSaveStatus('error');
    } finally {
      setIsSaving(false);
    }
  };

  const handleAIOptimize = async () => {
    setIsAILoading(true);

    try {
      // Simulate AI optimization
      await new Promise((resolve) => setTimeout(resolve, 2000));
      
      // AI suggests optimized configuration
      setConfig({
        vcpu: 2,
        memoryGb: 4,
        minReplicas: 2,
        maxReplicas: 8,
      });
    } finally {
      setIsAILoading(false);
    }
  };

  const updateConfig = (key: keyof ResourceConfig, value: number) => {
    setConfig((prev) => ({ ...prev, [key]: value }));
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-lg bg-[var(--accent-blue)]/10 flex items-center justify-center">
            <Server className="h-5 w-5 text-[var(--accent-blue)]" />
          </div>
          <div>
            <h1 className="text-xl font-semibold text-[var(--text-primary)]">
              Environment Settings
            </h1>
            <p className="text-sm text-[var(--text-secondary)]">
              {application.name} / {environment.name}
            </p>
          </div>
        </div>
        <Badge
          variant={environment.status === 'active' ? 'success' : 'neutral'}
          dot={environment.status === 'deploying'}
        >
          {environment.status}
        </Badge>
      </div>

      {/* AI Optimization Banner */}
      <Card padding="md" className="bg-gradient-to-r from-[var(--accent-purple)]/10 to-[var(--accent-blue)]/10 border-[var(--accent-purple)]/30">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="p-2 rounded-lg bg-[var(--accent-purple)]/20">
              <Sparkles className="h-5 w-5 text-[var(--accent-purple)]" />
            </div>
            <div>
              <h3 className="font-medium text-[var(--text-primary)]">
                AI-Powered Optimization
              </h3>
              <p className="text-sm text-[var(--text-secondary)]">
                Let AI analyze your workload and suggest optimal resource configuration
              </p>
            </div>
          </div>
          <Button
            onClick={handleAIOptimize}
            disabled={isAILoading}
            className="gap-2"
          >
            {isAILoading ? (
              <>
                <span className="h-4 w-4 border-2 border-current border-t-transparent rounded-full animate-spin" />
                Analyzing...
              </>
            ) : (
              <>
                <Sparkles className="h-4 w-4" />
                Change with AI
              </>
            )}
          </Button>
        </div>
      </Card>

      {/* Configuration Form */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Basic Settings */}
        <Card padding="md">
          <h2 className="text-lg font-medium text-[var(--text-primary)] mb-4">
            Basic Settings
          </h2>
          <div className="space-y-4">
            {/* Environment Name */}
            <div>
              <label className="block text-sm font-medium text-[var(--text-secondary)] mb-1.5">
                Environment Name
              </label>
              <input
                type="text"
                value={envName}
                onChange={(e) => setEnvName(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)] focus:border-transparent"
              />
            </div>

            {/* Region */}
            <div>
              <label className="block text-sm font-medium text-[var(--text-secondary)] mb-1.5">
                <MapPin className="h-4 w-4 inline mr-1" />
                Region
              </label>
              <select
                value={region}
                onChange={(e) => setRegion(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)] focus:border-transparent"
              >
                {REGIONS.map((r) => (
                  <option key={r.value} value={r.value}>
                    {r.label}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </Card>

        {/* Compute Resources */}
        <Card padding="md">
          <h2 className="text-lg font-medium text-[var(--text-primary)] mb-4">
            Compute Resources
          </h2>
          <div className="space-y-4">
            {/* vCPU */}
            <div>
              <label className="block text-sm font-medium text-[var(--text-secondary)] mb-1.5">
                <Cpu className="h-4 w-4 inline mr-1" />
                vCPU
              </label>
              <select
                value={config.vcpu}
                onChange={(e) => updateConfig('vcpu', parseFloat(e.target.value))}
                className="w-full px-3 py-2 rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)] focus:border-transparent"
              >
                {VCPU_OPTIONS.map((v) => (
                  <option key={v} value={v}>
                    {v} vCPU
                  </option>
                ))}
              </select>
            </div>

            {/* Memory */}
            <div>
              <label className="block text-sm font-medium text-[var(--text-secondary)] mb-1.5">
                <HardDrive className="h-4 w-4 inline mr-1" />
                Memory
              </label>
              <select
                value={config.memoryGb}
                onChange={(e) => updateConfig('memoryGb', parseFloat(e.target.value))}
                className="w-full px-3 py-2 rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)] focus:border-transparent"
              >
                {MEMORY_OPTIONS.map((m) => (
                  <option key={m} value={m}>
                    {m} GB
                  </option>
                ))}
              </select>
            </div>
          </div>
        </Card>

        {/* Auto Scaling */}
        <Card padding="md" className="lg:col-span-2">
          <h2 className="text-lg font-medium text-[var(--text-primary)] mb-4">
            <Layers className="h-5 w-5 inline mr-2" />
            Auto Scaling
          </h2>
          <div className="grid gap-6 sm:grid-cols-2">
            {/* Min Replicas */}
            <div>
              <label className="block text-sm font-medium text-[var(--text-secondary)] mb-1.5">
                Minimum Replicas
              </label>
              <input
                type="number"
                min={1}
                max={config.maxReplicas}
                value={config.minReplicas}
                onChange={(e) =>
                  updateConfig('minReplicas', Math.max(1, parseInt(e.target.value) || 1))
                }
                className="w-full px-3 py-2 rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)] focus:border-transparent"
              />
              <p className="text-xs text-[var(--text-tertiary)] mt-1">
                Minimum number of instances to keep running
              </p>
            </div>

            {/* Max Replicas */}
            <div>
              <label className="block text-sm font-medium text-[var(--text-secondary)] mb-1.5">
                Maximum Replicas
              </label>
              <input
                type="number"
                min={config.minReplicas}
                max={100}
                value={config.maxReplicas}
                onChange={(e) =>
                  updateConfig('maxReplicas', Math.max(config.minReplicas, parseInt(e.target.value) || 1))
                }
                className="w-full px-3 py-2 rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)] focus:border-transparent"
              />
              <p className="text-xs text-[var(--text-tertiary)] mt-1">
                Maximum instances during peak load
              </p>
            </div>
          </div>

          {/* Scaling Preview */}
          <div className="mt-4 p-3 rounded-lg bg-[var(--background-tertiary)]">
            <p className="text-sm text-[var(--text-secondary)]">
              <span className="font-medium">Scaling Range:</span>{' '}
              {config.minReplicas} - {config.maxReplicas} replicas
            </p>
            <p className="text-xs text-[var(--text-tertiary)] mt-1">
              Estimated cost: ${((config.vcpu * 0.04 + config.memoryGb * 0.01) * config.minReplicas * 730).toFixed(2)} - ${((config.vcpu * 0.04 + config.memoryGb * 0.01) * config.maxReplicas * 730).toFixed(2)}/month
            </p>
          </div>
        </Card>
      </div>

      {/* Save Actions */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-4 pt-4 border-t border-[var(--border-default)]">
        <div className="flex items-center gap-2">
          {saveStatus === 'success' && (
            <span className="flex items-center gap-1 text-sm text-[var(--status-success)]">
              <CheckCircle2 className="h-4 w-4" />
              Changes saved successfully
            </span>
          )}
          {saveStatus === 'error' && (
            <span className="flex items-center gap-1 text-sm text-[var(--status-error)]">
              <AlertCircle className="h-4 w-4" />
              Failed to save changes
            </span>
          )}
          {hasChanges && saveStatus === 'idle' && (
            <span className="text-sm text-[var(--text-tertiary)]">
              You have unsaved changes
            </span>
          )}
        </div>
        <div className="flex items-center gap-3">
          <Button
            variant="ghost"
            onClick={handleReset}
            disabled={!hasChanges || isSaving}
          >
            <RotateCcw className="h-4 w-4" />
            Reset
          </Button>
          <Button
            onClick={handleSave}
            disabled={!hasChanges || isSaving}
          >
            {isSaving ? (
              <>
                <span className="h-4 w-4 border-2 border-current border-t-transparent rounded-full animate-spin" />
                Saving...
              </>
            ) : (
              <>
                <Save className="h-4 w-4" />
                Save Changes
              </>
            )}
          </Button>
        </div>
      </div>
    </div>
  );
}

EnvironmentSettingsClient.displayName = 'EnvironmentSettingsClient';
