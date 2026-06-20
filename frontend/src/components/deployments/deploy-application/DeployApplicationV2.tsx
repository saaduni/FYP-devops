'use client';

import * as React from 'react';
import { useRouter } from 'next/navigation';
import { Button } from '@/components/ui/button';
import { ApplicationPreviewCard } from './ApplicationPreviewCard';
import { DeploymentChatInterface } from './DeploymentChatInterface';
import { DeployEnvVarsPanel, type ComponentInfo } from './DeployEnvVarsPanel';
import { NonDeployableGuidance } from '../NonDeployableGuidance';
import { ComponentSelector } from '../ComponentSelector';
import { useDeploymentGuidance } from '@/hooks/useDeploymentGuidance';
import type { Application } from '@/types';
import { ArrowLeft, Loader2 } from 'lucide-react';

interface DeployApplicationV2Props {
  application: Application;
  authToken?: string;
  onClose?: () => void;
  onConfigGenerated?: (config: any) => void;
  onStartDeploy?: (selectedComponent?: string) => void;
  isDeploying?: boolean;
}

/**
 * DeployApplicationV2 - Phase 4 Implementation
 *
 * Implements 3-case system:
 * 1. Not Deployable - Shows guidance
 * 2. Component Selector - Shows component cards (each component is deployed individually)
 * 3. Deploy Ready - Shows chat with deploy button
 */
export function DeployApplicationV2({
  application,
  authToken,
  onClose,
  onConfigGenerated,
  onStartDeploy,
  isDeploying = false,
}: DeployApplicationV2Props) {
  const router = useRouter();
  const [selectedComponent, setSelectedComponent] = React.useState<string | undefined>();
  const [chatSessionId] = React.useState(() => `deploy-${application.appId}-${Date.now()}`);
  const envVarsSaveRef = React.useRef<(() => Promise<boolean>) | null>(null);

  // Fetch deployment guidance
  const { guidance, isLoading, error, refetch } = useDeploymentGuidance(
    application.appId,
    selectedComponent
  );

  const handleComponentSelect = async (componentId: string) => {
    setSelectedComponent(componentId);

    // Trigger Phase 2: Deep analysis of selected component
    try {
      console.log(`📋 Triggering deep analysis for component: ${componentId}`);

      const response = await fetch(
        `/api/applications/${application.appId}/analyze-component?component_id=${componentId}`,
        {
          method: 'POST',
          credentials: 'include',
        }
      );

      if (!response.ok) {
        throw new Error('Component analysis failed');
      }

      const result = await response.json();
      console.log('✓ Component analysis complete:', result);
    } catch (error) {
      console.error('Component analysis error:', error);
    }
  };

  const handleBack = () => {
    if (selectedComponent) {
      // Go back to component selector
      setSelectedComponent(undefined);
    } else if (onClose) {
      onClose();
    } else {
      router.push(`/applications/${application.appId}`);
    }
  };

  return (
    <div className="h-full flex flex-col bg-[var(--background-primary)]">
      {/* Top bar — replaces the previous duplicate-styled header. Compact and
          full-bleed so it slots neatly into the deploy workspace. */}
      <header className="flex items-center justify-between px-6 py-3 border-b border-[var(--border-default)] bg-[var(--background-secondary)] flex-shrink-0">
        <div className="flex items-center gap-3 min-w-0">
          <Button variant="ghost" size="icon" onClick={handleBack} className="h-8 w-8">
            <ArrowLeft className="h-4 w-4" />
          </Button>
          <div className="min-w-0">
            <h1 className="text-sm font-semibold text-[var(--text-primary)] truncate">
              Deploy {application.name}
            </h1>
            <p className="text-xs text-[var(--text-tertiary)] truncate">
              {application.sourceRepo
                ? `${application.sourceRepo.owner}/${application.sourceRepo.repo}`
                : 'No repository'}
            </p>
          </div>
        </div>
      </header>

      {/* Content — strict flex layout so the chat fills exactly the available
          viewport and never produces dead space below it. */}
      <div className="flex-1 min-h-0 flex overflow-hidden">
        {/* Left column — fixed width, internally scrollable. */}
        <aside className="hidden lg:flex w-[340px] flex-shrink-0 flex-col gap-4 p-5 border-r border-[var(--border-default)] bg-[var(--background-secondary)] overflow-y-auto">
          <ApplicationPreviewCard
            application={application}
            phase={isDeploying ? 'deploying' : 'configure'}
          />
          <DeployEnvVarsPanel
            appId={application.appId}
            components={guidance?.components?.map(c => ({
              id: c.id,
              name: c.name,
              framework: c.framework || '',
              path: c.path || '',
              database: (c as any).database,
              suggestedEnvVars: (c as any).suggestedEnvVars,
            })) || []}
            onSaveRef={envVarsSaveRef}
          />
        </aside>

        {/* Right column — fills remaining space, chat occupies full height. */}
        <section className="flex-1 min-w-0 min-h-0 flex flex-col">
          {isLoading ? (
            <div className="flex-1 flex items-center justify-center">
              <div className="text-center space-y-3">
                <Loader2 className="h-7 w-7 animate-spin text-[var(--accent-purple)] mx-auto" />
                <p className="text-sm text-[var(--text-secondary)]">
                  Analyzing deployment options…
                </p>
              </div>
            </div>
          ) : error ? (
            <div className="flex-1 flex items-center justify-center">
              <div className="text-center space-y-4">
                <p className="text-sm text-[var(--status-error)]">{error}</p>
                <Button onClick={() => refetch()}>Retry</Button>
              </div>
            </div>
          ) : guidance ? (
            <>
              {guidance.guidance_type === 'not_deployable' && (
                <div className="flex-1 overflow-auto p-6">
                  <NonDeployableGuidance
                    message={guidance.display_prompt || guidance.system_prompt}
                    reason={getNonDeployableReason(guidance)}
                  />
                </div>
              )}

              {guidance.guidance_type === 'component_selector' && (
                <div className="flex-1 overflow-auto p-6">
                  <ComponentSelector
                    components={guidance.components}
                    onSelectComponent={handleComponentSelect}
                  />
                </div>
              )}

              {guidance.guidance_type === 'deploy_ready' && (
                <DeploymentChatInterface
                  application={application}
                  authToken={authToken}
                  showDeployButton={guidance.show_deploy_button}
                  systemPrompt={guidance.system_prompt}
                  selectedComponent={selectedComponent}
                  sessionId={chatSessionId}
                  onConfigGenerated={onConfigGenerated}
                  onStartDeploy={async () => {
                    if (envVarsSaveRef.current) {
                      try {
                        await envVarsSaveRef.current();
                      } catch {}
                    }
                    onStartDeploy?.(selectedComponent);
                  }}
                  isDeploying={isDeploying}
                />
              )}
            </>
          ) : (
            <div className="flex-1 flex items-center justify-center">
              <p className="text-sm text-[var(--text-secondary)]">
                No guidance available. Please analyze the repository first.
              </p>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

/**
 * Extract non-deployable reason from guidance
 */
function getNonDeployableReason(guidance: any): string {
  // Try to extract reason from system prompt
  const prompt = guidance.system_prompt.toLowerCase();
  
  if (prompt.includes('mobile')) return 'mobile_app';
  if (prompt.includes('game')) return 'game';
  if (prompt.includes('desktop')) return 'desktop_app';
  if (prompt.includes('library') || prompt.includes('package')) return 'library';
  
  return 'unknown';
}
