'use client';

import * as React from 'react';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import type { Application } from '@/types';
import type { AIGeneratedConfig, DeploymentConfig } from './types';
import { 
  Sparkles, 
  Send, 
  Loader2, 
  Check, 
  Server, 
  Cpu, 
  HardDrive, 
  GitBranch,
  RefreshCw,
  Lightbulb
} from 'lucide-react';

interface AIConfigPanelProps {
  application: Application;
  onConfigGenerated: (config: DeploymentConfig) => void;
  onStartDeploy: () => void;
  isDeploying: boolean;
}

/**
 * AI-powered configuration panel
 * User can ask AI to generate deployment config
 */
export function AIConfigPanel({
  application,
  onConfigGenerated,
  onStartDeploy,
  isDeploying,
}: AIConfigPanelProps) {
  const [prompt, setPrompt] = React.useState('');
  const [isGenerating, setIsGenerating] = React.useState(false);
  const [generatedConfig, setGeneratedConfig] = React.useState<AIGeneratedConfig | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  const handleGenerate = async () => {
    if (!prompt.trim() && !generatedConfig) {
      // Use default prompt if empty
      setPrompt('Deploy to production with optimal settings');
    }

    setIsGenerating(true);
    setError(null);

    try {
      // Simulate AI generation (in real app, this would call an API)
      await new Promise((resolve) => setTimeout(resolve, 2000));

      // Generate mock config based on application and prompt
      const mockConfig: AIGeneratedConfig = generateMockConfig(application, prompt);
      
      setGeneratedConfig(mockConfig);
      onConfigGenerated(mockConfig);
    } catch (err) {
      setError('Failed to generate configuration. Please try again.');
    } finally {
      setIsGenerating(false);
    }
  };

  const handleRegenerate = () => {
    setGeneratedConfig(null);
    handleGenerate();
  };

  const suggestedPrompts = [
    'Deploy to production with high availability',
    'Deploy with minimal resources',
    'Production deploy with auto-scaling',
    'Deploy with 3 replicas for redundancy',
  ];

  return (
    <div className="space-y-6 pb-4">
      {/* AI Input Section */}
      <section className="space-y-3">
        <div className="flex items-center gap-2">
          <Sparkles className="h-5 w-5 text-[var(--accent-purple)]" />
          <h3 className="text-sm font-medium text-[var(--text-primary)]">
            AI Configuration Assistant
          </h3>
        </div>
        
        <p className="text-sm text-[var(--text-secondary)]">
          Describe how you want to deploy and AI will generate the optimal configuration.
        </p>

        {/* Prompt Input */}
        <div className="relative">
          <textarea
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="e.g., Deploy to production with 3 replicas and auto-scaling..."
            rows={3}
            className="w-full rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] px-4 py-3 pr-12 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)] resize-none focus:outline-none focus:ring-2 focus:ring-[var(--accent-purple)]"
            disabled={isGenerating}
          />
          <Button
            variant="ghost"
            size="icon"
            onClick={handleGenerate}
            disabled={isGenerating}
            className="absolute right-2 bottom-2 h-8 w-8 text-[var(--accent-purple)] hover:bg-[var(--accent-purple)]/10"
          >
            {isGenerating ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Send className="h-4 w-4" />
            )}
          </Button>
        </div>

        {/* Suggested Prompts */}
        {!generatedConfig && (
          <div className="flex flex-wrap gap-2">
            {suggestedPrompts.map((suggestion, index) => (
              <button
                key={index}
                onClick={() => setPrompt(suggestion)}
                className="px-3 py-1.5 text-xs rounded-full border border-[var(--border-default)] bg-[var(--background-tertiary)] text-[var(--text-secondary)] hover:border-[var(--accent-purple)] hover:text-[var(--accent-purple)] transition-colors"
              >
                {suggestion}
              </button>
            ))}
          </div>
        )}
      </section>

      {/* Error Message */}
      {error && (
        <div className="p-3 rounded-lg bg-[var(--status-error)]/10 border border-[var(--status-error)]/20">
          <p className="text-sm text-[var(--status-error)]">{error}</p>
        </div>
      )}

      {/* Generated Config Display */}
      {generatedConfig && (
        <section className="space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Check className="h-4 w-4 text-[var(--status-success)]" />
              <h3 className="text-sm font-medium text-[var(--text-primary)]">
                Generated Configuration
              </h3>
            </div>
            <Button
              variant="ghost"
              size="sm"
              onClick={handleRegenerate}
              disabled={isGenerating}
            >
              <RefreshCw className="h-4 w-4" />
              Regenerate
            </Button>
          </div>

          {/* Config Summary Cards */}
          <div className="grid gap-3 sm:grid-cols-2">
            <ConfigCard
              icon={<Server className="h-4 w-4" />}
              label="Environment"
              value={generatedConfig.environment}
              subValue={generatedConfig.region}
            />
            <ConfigCard
              icon={<GitBranch className="h-4 w-4" />}
              label="Branch"
              value={generatedConfig.branch}
            />
            <ConfigCard
              icon={<Cpu className="h-4 w-4" />}
              label="Resources"
              value={`${generatedConfig.resources.vcpu} vCPU / ${generatedConfig.resources.memoryGb} GB`}
            />
            <ConfigCard
              icon={<HardDrive className="h-4 w-4" />}
              label="Replicas"
              value={`${generatedConfig.resources.minReplicas} - ${generatedConfig.resources.maxReplicas}`}
            />
          </div>

          {/* AI Reasoning */}
          {generatedConfig.reasoning && (
            <Card padding="md" className="bg-[var(--accent-purple)]/5 border-[var(--accent-purple)]/20">
              <div className="flex items-start gap-3">
                <Lightbulb className="h-4 w-4 text-[var(--accent-purple)] mt-0.5 flex-shrink-0" />
                <div>
                  <p className="text-xs font-medium text-[var(--accent-purple)] mb-1">
                    AI Reasoning
                  </p>
                  <p className="text-sm text-[var(--text-secondary)]">
                    {generatedConfig.reasoning}
                  </p>
                </div>
              </div>
            </Card>
          )}

          {/* Suggestions */}
          {generatedConfig.suggestions && generatedConfig.suggestions.length > 0 && (
            <div className="space-y-2">
              <p className="text-xs font-medium text-[var(--text-tertiary)]">
                Suggestions
              </p>
              <ul className="space-y-1">
                {generatedConfig.suggestions.map((suggestion, index) => (
                  <li
                    key={index}
                    className="flex items-start gap-2 text-sm text-[var(--text-secondary)]"
                  >
                    <span className="text-[var(--accent-purple)]">•</span>
                    {suggestion}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Deploy Button */}
          <div className="pt-4 border-t border-[var(--border-default)]">
            <Button
              onClick={onStartDeploy}
              loading={isDeploying}
              className="w-full bg-[var(--accent-purple)] hover:bg-[var(--accent-purple)]/90"
              size="lg"
            >
              {!isDeploying && <Sparkles className="h-4 w-4" />}
              Start Deployment
            </Button>
          </div>
        </section>
      )}

      {/* Initial State - No Config Yet */}
      {!generatedConfig && !isGenerating && (
        <div className="flex flex-col items-center justify-center py-8 text-center">
          <div className="w-16 h-16 rounded-full bg-[var(--accent-purple)]/10 flex items-center justify-center mb-4">
            <Sparkles className="h-8 w-8 text-[var(--accent-purple)]" />
          </div>
          <p className="text-sm text-[var(--text-secondary)] mb-4">
            Enter a prompt above or click generate to let AI create an optimal deployment configuration
          </p>
          <Button onClick={handleGenerate} variant="secondary">
            <Sparkles className="h-4 w-4" />
            Generate Config
          </Button>
        </div>
      )}

      {/* Loading State */}
      {isGenerating && (
        <div className="flex flex-col items-center justify-center py-8">
          <Loader2 className="h-8 w-8 text-[var(--accent-purple)] animate-spin mb-4" />
          <p className="text-sm text-[var(--text-secondary)]">
            Analyzing your application and generating optimal configuration...
          </p>
        </div>
      )}
    </div>
  );
}

function ConfigCard({
  icon,
  label,
  value,
  subValue,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  subValue?: string;
}) {
  return (
    <div className="p-3 rounded-lg bg-[var(--background-tertiary)] border border-[var(--border-default)]">
      <div className="flex items-center gap-2 text-[var(--text-tertiary)] mb-1">
        {icon}
        <span className="text-xs">{label}</span>
      </div>
      <p className="text-sm font-medium text-[var(--text-primary)]">{value}</p>
      {subValue && (
        <p className="text-xs text-[var(--text-tertiary)]">{subValue}</p>
      )}
    </div>
  );
}

/**
 * Generate mock configuration based on application and prompt
 */
function generateMockConfig(application: Application, prompt: string): AIGeneratedConfig {
  const lowerPrompt = prompt.toLowerCase();
  
  // Production-only environment (Option C - simplified)
  const environment = 'Production';
  let resources = { vcpu: 2, memoryGb: 4, minReplicas: 2, maxReplicas: 4 };
  let reasoning = '';
  const suggestions: string[] = [];

  if (lowerPrompt.includes('high availability') || lowerPrompt.includes('ha') || lowerPrompt.includes('redundancy')) {
    resources = { vcpu: 4, memoryGb: 8, minReplicas: 3, maxReplicas: 10 };
    reasoning = 'Configured production with high availability settings. Auto-scaling from 3 to 10 replicas to handle traffic spikes.';
    suggestions.push('Consider enabling CDN for static assets');
    suggestions.push('Set up monitoring alerts for high CPU usage');
  } else if (lowerPrompt.includes('minimal') || lowerPrompt.includes('small') || lowerPrompt.includes('low')) {
    resources = { vcpu: 1, memoryGb: 2, minReplicas: 1, maxReplicas: 2 };
    reasoning = 'Configured production with minimal resources for cost efficiency. Suitable for low-traffic applications.';
    suggestions.push('Consider scaling up if traffic increases');
  } else {
    reasoning = 'Configured production with standard resources. Balanced for typical workloads with auto-scaling enabled.';
    suggestions.push('Monitor performance and adjust resources as needed');
  }

  // Check for scaling keywords
  if (lowerPrompt.includes('auto-scaling') || lowerPrompt.includes('scale')) {
    resources.maxReplicas = Math.max(resources.maxReplicas, 10);
    suggestions.push('Auto-scaling configured based on CPU utilization');
  }

  // Check for high availability
  if (lowerPrompt.includes('high availability') || lowerPrompt.includes('ha')) {
    resources.minReplicas = Math.max(resources.minReplicas, 3);
    suggestions.push('Multi-AZ deployment recommended for true HA');
  }

  const existingEnv = application.environments.find((e) => e.name === environment);
  const region = existingEnv?.region || 'us-east-1';
  const branch = application.sourceRepo?.branch || 'main';

  return {
    environment,
    region,
    branch,
    deploymentType: 'auto',
    resources,
    buildCommand: 'npm run build',
    startCommand: 'npm start',
    envVariables: [],
    reasoning,
    suggestions,
  };
}

AIConfigPanel.displayName = 'AIConfigPanel';
