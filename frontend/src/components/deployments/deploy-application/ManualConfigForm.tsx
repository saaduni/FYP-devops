'use client';

import * as React from 'react';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import type { Application, ResourceConfig } from '@/types';
import type { DeploymentConfig, EnvVariable } from './types';
import RepoTreeSelector from './RepoTreeSelector';
import { Plus, Trash2, Eye, EyeOff, Cpu, HardDrive, Server, Globe, Terminal, Activity, Database, Layers, Folder } from 'lucide-react';

interface ManualConfigFormProps {
  application: Application;
  config: DeploymentConfig;
  onConfigChange: (config: DeploymentConfig) => void;
  onStartDeploy: () => void;
  isDeploying: boolean;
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
    description: 'Low traffic',
    config: { vcpu: 1, memoryGb: 2, minReplicas: 1, maxReplicas: 2 },
  },
  {
    name: 'Medium',
    description: 'Standard workloads',
    config: { vcpu: 2, memoryGb: 4, minReplicas: 2, maxReplicas: 4 },
  },
  {
    name: 'Large',
    description: 'High traffic',
    config: { vcpu: 4, memoryGb: 8, minReplicas: 3, maxReplicas: 10 },
  },
];

const DEPLOYMENT_TYPES = [
  { value: 'auto', label: 'Auto-detect', description: 'Let the system choose the best deployment type based on your code.' },
  { value: 'static_site', label: 'Static Site (S3 + CloudFront)', description: 'For React, Vue, Angular, and other static frontends.' },
  { value: 'ecs_app', label: 'Container App (ECS + ALB)', description: 'For Node.js, Python, Go, and other containerized backends.' },
  { value: 'ecs_with_db', label: 'Container App + Database (ECS + RDS)', description: 'For full-stack apps that need a managed database.' },
  { value: 'ec2_app', label: 'VM App (EC2)', description: 'Traditional virtual machine deployment.' },
];

const DB_INSTANCE_TYPES = [
  { value: 'db.t3.micro', label: 'db.t3.micro (1 vCPU, 1 GB)' },
  { value: 'db.t3.small', label: 'db.t3.small (1 vCPU, 2 GB)' },
  { value: 'db.t3.medium', label: 'db.t3.medium (2 vCPU, 4 GB)' },
  { value: 'db.t3.large', label: 'db.t3.large (2 vCPU, 8 GB)' },
];

/**
 * Manual configuration form for deployment
 * All wizard steps combined into a single scrollable form
 */
export function ManualConfigForm({
  application,
  config,
  onConfigChange,
  onStartDeploy,
  isDeploying,
}: ManualConfigFormProps) {
  const [treeLoading, setTreeLoading] = React.useState(true);

  const updateConfig = (updates: Partial<DeploymentConfig>) => {
    onConfigChange({ ...config, ...updates });
  };

  const updateResources = (resources: ResourceConfig) => {
    updateConfig({ resources });
  };

  const addEnvVariable = () => {
    updateConfig({
      envVariables: [...config.envVariables, { key: '', value: '', isSecret: false }],
    });
  };

  const removeEnvVariable = (index: number) => {
    updateConfig({
      envVariables: config.envVariables.filter((_, i) => i !== index),
    });
  };

  const updateEnvVariable = (index: number, updates: Partial<EnvVariable>) => {
    const newVars = [...config.envVariables];
    newVars[index] = { ...newVars[index], ...updates };
    updateConfig({ envVariables: newVars });
  };

  const selectedPreset = RESOURCE_PRESETS.find(
    (p) =>
      p.config.vcpu === config.resources.vcpu &&
      p.config.memoryGb === config.resources.memoryGb
  );

  const needsDb = config.deploymentType === 'ecs_with_db' || config.deploymentType === 'ec2_app';

  return (
    <div className="space-y-8 pb-4 max-w-3xl">
      {/* Environment Info - Production Only */}
      <section className="space-y-3">
        <h3 className="text-sm font-medium text-[var(--text-primary)] flex items-center gap-2">
          <Server className="h-4 w-4 text-[var(--accent-blue)]" /> Target Environment
        </h3>
        <div className="p-3 rounded-lg border border-[var(--accent-blue)] bg-[var(--accent-blue)]/5">
          <div className="flex items-center gap-2 mb-1">
            <span className="text-sm font-medium text-[var(--text-primary)]">
              Production
            </span>
          </div>
          <p className="text-xs text-[var(--text-tertiary)]">{config.region}</p>
        </div>
      </section>

      {/* Deployment Type */}
      <section className="space-y-3">
        <h3 className="text-sm font-medium text-[var(--text-primary)] flex items-center gap-2">
          <Layers className="h-4 w-4 text-[var(--accent-purple)]" /> Deployment Type
        </h3>
        <div className="grid gap-2">
          {DEPLOYMENT_TYPES.map((type) => (
            <button
              key={type.value}
              type="button"
              onClick={() => updateConfig({ deploymentType: type.value as DeploymentConfig['deploymentType'] })}
              className={`p-3 rounded-lg border text-left transition-all ${
                config.deploymentType === type.value
                  ? 'border-[var(--accent-purple)] bg-[var(--accent-purple)]/5'
                  : 'border-[var(--border-default)] hover:border-[var(--border-hover)] bg-[var(--background-tertiary)]'
              }`}
            >
              <p className="text-sm font-medium text-[var(--text-primary)]">{type.label}</p>
              <p className="text-xs text-[var(--text-tertiary)]">{type.description}</p>
            </button>
          ))}
        </div>
      </section>

      {/* Region */}
      <section className="space-y-3">
        <h3 className="text-sm font-medium text-[var(--text-primary)] flex items-center gap-2">
          <Globe className="h-4 w-4 text-[var(--accent-blue)]" /> AWS Region
        </h3>
        <select
          value={config.region}
          onChange={(e) => updateConfig({ region: e.target.value })}
          className="flex h-10 w-full rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] px-3 py-2 text-sm text-[var(--text-primary)] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-blue)]"
        >
          {AWS_REGIONS.map((region) => (
            <option key={region.value} value={region.value}>
              {region.label}
            </option>
          ))}
        </select>
      </section>

      {/* Branch Selection (for GitHub) */}
      {application.sourceType === 'github' && (
        <section className="space-y-3">
          <h3 className="text-sm font-medium text-[var(--text-primary)]">Branch</h3>
          <Input
            placeholder="main"
            value={config.branch}
            onChange={(e) => updateConfig({ branch: e.target.value })}
          />
        </section>
      )}

      {/* Resource Configuration */}
      <section className="space-y-3">
        <h3 className="text-sm font-medium text-[var(--text-primary)] flex items-center gap-2">
          <Cpu className="h-4 w-4 text-[var(--accent-blue)]" /> Resources
        </h3>
        <div className="grid gap-2 sm:grid-cols-3">
          {RESOURCE_PRESETS.map((preset) => (
            <button
              key={preset.name}
              type="button"
              onClick={() => updateResources(preset.config)}
              className={`p-3 rounded-lg border text-left transition-all ${
                selectedPreset?.name === preset.name
                  ? 'border-[var(--accent-blue)] bg-[var(--accent-blue)]/5'
                  : 'border-[var(--border-default)] hover:border-[var(--border-hover)] bg-[var(--background-tertiary)]'
              }`}
            >
              <p className="text-sm font-medium text-[var(--text-primary)]">{preset.name}</p>
              <p className="text-xs text-[var(--text-tertiary)] mb-2">{preset.description}</p>
              <div className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
                <span className="flex items-center gap-1">
                  <Cpu className="h-3 w-3" />{preset.config.vcpu}
                </span>
                <span className="flex items-center gap-1">
                  <HardDrive className="h-3 w-3" />{preset.config.memoryGb}GB
                </span>
              </div>
            </button>
          ))}
        </div>

        {/* Custom resources */}
        <div className="grid gap-3 sm:grid-cols-4 pt-3 border-t border-[var(--border-default)]">
          <div className="flex flex-col gap-1">
            <label className="text-xs text-[var(--text-tertiary)]">vCPU</label>
            <input
              type="number"
              min={1}
              max={16}
              value={config.resources.vcpu}
              onChange={(e) =>
                updateResources({ ...config.resources, vcpu: parseInt(e.target.value) || 1 })
              }
              className="h-9 rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] px-3 text-sm text-[var(--text-primary)]"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs text-[var(--text-tertiary)]">Memory (GB)</label>
            <input
              type="number"
              min={1}
              max={64}
              value={config.resources.memoryGb}
              onChange={(e) =>
                updateResources({ ...config.resources, memoryGb: parseInt(e.target.value) || 1 })
              }
              className="h-9 rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] px-3 text-sm text-[var(--text-primary)]"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs text-[var(--text-tertiary)]">Min Replicas</label>
            <input
              type="number"
              min={1}
              max={config.resources.maxReplicas}
              value={config.resources.minReplicas}
              onChange={(e) =>
                updateResources({ ...config.resources, minReplicas: parseInt(e.target.value) || 1 })
              }
              className="h-9 rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] px-3 text-sm text-[var(--text-primary)]"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs text-[var(--text-tertiary)]">Max Replicas</label>
            <input
              type="number"
              min={config.resources.minReplicas}
              max={100}
              value={config.resources.maxReplicas}
              onChange={(e) =>
                updateResources({ ...config.resources, maxReplicas: parseInt(e.target.value) || 1 })
              }
              className="h-9 rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] px-3 text-sm text-[var(--text-primary)]"
            />
          </div>
        </div>
      </section>

      {/* DB Instance Type */}
      {needsDb && (
        <section className="space-y-3">
          <h3 className="text-sm font-medium text-[var(--text-primary)] flex items-center gap-2">
            <Database className="h-4 w-4 text-[var(--accent-blue)]" /> Database Instance
          </h3>
          <select
            value={config.dbInstanceType || 'db.t3.micro'}
            onChange={(e) => updateConfig({ dbInstanceType: e.target.value })}
            className="flex h-10 w-full rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] px-3 py-2 text-sm text-[var(--text-primary)] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-blue)]"
          >
            {DB_INSTANCE_TYPES.map((db) => (
              <option key={db.value} value={db.value}>{db.label}</option>
            ))}
          </select>
        </section>
      )}

      {/* Runtime Configuration */}
      <section className="space-y-3">
        <h3 className="text-sm font-medium text-[var(--text-primary)] flex items-center gap-2">
          <Terminal className="h-4 w-4 text-[var(--accent-purple)]" /> Runtime Configuration
        </h3>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="flex flex-col gap-1">
            <label className="text-xs text-[var(--text-tertiary)]">Port</label>
            <input
              type="number"
              min={1}
              max={65535}
              placeholder="3000"
              value={config.port || ''}
              onChange={(e) => updateConfig({ port: parseInt(e.target.value) || undefined })}
              className="h-9 rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] px-3 text-sm text-[var(--text-primary)]"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs text-[var(--text-tertiary)]">Health Check Path</label>
            <input
              type="text"
              placeholder="/health"
              value={config.healthCheckPath || ''}
              onChange={(e) => updateConfig({ healthCheckPath: e.target.value })}
              className="h-9 rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] px-3 text-sm text-[var(--text-primary)]"
            />
          </div>
        </div>
      </section>

      {/* Source / Base Path */}
      <section className="space-y-3">
        <h3 className="text-sm font-medium text-[var(--text-primary)] flex items-center gap-2">
          <Folder className="h-4 w-4 text-[var(--accent-blue)]" /> Root Directory
        </h3>
        {treeLoading && (
          <div className="rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] p-4 space-y-3 animate-pulse">
            <div className="flex items-center gap-2">
              <div className="h-4 w-4 rounded-full bg-[var(--border-default)]" />
              <div className="h-4 w-32 rounded bg-[var(--border-default)]" />
            </div>
            <div className="space-y-2 pl-6">
              <div className="h-8 w-full rounded bg-[var(--border-default)]" />
              <div className="h-8 w-4/5 rounded bg-[var(--border-default)]" />
              <div className="h-8 w-3/5 rounded bg-[var(--border-default)]" />
            </div>
          </div>
        )}
        <div className={treeLoading ? 'hidden' : undefined}>
          <RepoTreeSelector
            appId={application.appId}
            repoName={application.sourceRepo?.repo || application.name}
            selectedPath={config.basePath || ''}
            onSelect={(path) => updateConfig({ basePath: path })}
            onLoadingChange={setTreeLoading}
          />
        </div>
      </section>

      {/* Build Commands */}
      <section className="space-y-3">
        <h3 className="text-sm font-medium text-[var(--text-primary)] flex items-center gap-2">
          <Terminal className="h-4 w-4 text-[var(--accent-purple)]" /> Build Configuration
        </h3>
        <div className="space-y-3">
          <div className="flex flex-col gap-1">
            <label className="text-xs text-[var(--text-tertiary)]">Build Command</label>
            <Input
              placeholder="npm run build"
              value={config.buildCommand || ''}
              onChange={(e) => updateConfig({ buildCommand: e.target.value })}
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs text-[var(--text-tertiary)]">Start Command</label>
            <Input
              placeholder="npm start"
              value={config.startCommand || ''}
              onChange={(e) => updateConfig({ startCommand: e.target.value })}
            />
          </div>
        </div>
      </section>

      {/* Environment Variables */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-medium text-[var(--text-primary)] flex items-center gap-2">
            <Activity className="h-4 w-4 text-[var(--accent-blue)]" /> Environment Variables
          </h3>
          <Button variant="ghost" size="sm" onClick={addEnvVariable}>
            <Plus className="h-4 w-4" />
            Add Variable
          </Button>
        </div>

        {config.envVariables.length > 0 ? (
          <div className="space-y-2">
            {config.envVariables.map((envVar, index) => (
              <EnvVariableRow
                key={index}
                envVar={envVar}
                onUpdate={(updates) => updateEnvVariable(index, updates)}
                onRemove={() => removeEnvVariable(index)}
              />
            ))}
          </div>
        ) : (
          <p className="text-sm text-[var(--text-tertiary)] py-4 text-center">
            No environment variables configured
          </p>
        )}
      </section>

      {/* Deploy Button */}
      <div className="pt-4 border-t border-[var(--border-default)]">
        <Button
          onClick={onStartDeploy}
          loading={isDeploying}
          className="w-full"
          size="lg"
        >
          Start Deployment
        </Button>
      </div>
    </div>
  );
}

function EnvVariableRow({
  envVar,
  onUpdate,
  onRemove,
}: {
  envVar: EnvVariable;
  onUpdate: (updates: Partial<EnvVariable>) => void;
  onRemove: () => void;
}) {
  const [showValue, setShowValue] = React.useState(false);

  return (
    <div className="flex items-center gap-2">
      <Input
        placeholder="KEY"
        value={envVar.key}
        onChange={(e) => onUpdate({ key: e.target.value })}
        className="flex-1 font-mono text-xs"
      />
      <div className="relative flex-1">
        <Input
          type={showValue || !envVar.isSecret ? 'text' : 'password'}
          placeholder="value"
          value={envVar.value}
          onChange={(e) => onUpdate({ value: e.target.value })}
          className="pr-8 font-mono text-xs"
        />
        {envVar.isSecret && (
          <button
            type="button"
            onClick={() => setShowValue(!showValue)}
            className="absolute right-2 top-1/2 -translate-y-1/2 text-[var(--text-tertiary)] hover:text-[var(--text-secondary)]"
          >
            {showValue ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
          </button>
        )}
      </div>
      <Button
        variant="ghost"
        size="icon"
        onClick={() => onUpdate({ isSecret: !envVar.isSecret })}
        className={`h-9 w-9 ${envVar.isSecret ? 'text-[var(--status-warning)]' : 'text-[var(--text-tertiary)]'}`}
        title={envVar.isSecret ? 'Secret (click to make visible)' : 'Not secret (click to hide)'}
      >
        {envVar.isSecret ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
      </Button>
      <Button
        variant="ghost"
        size="icon"
        onClick={onRemove}
        className="h-9 w-9 text-[var(--text-tertiary)] hover:text-[var(--status-error)]"
      >
        <Trash2 className="h-4 w-4" />
      </Button>
    </div>
  );
}

ManualConfigForm.displayName = 'ManualConfigForm';
