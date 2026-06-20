'use client';

import { DeployApplicationV2 } from '@/components/deployments/deploy-application/DeployApplicationV2';
import { DeploymentLogsPanel, DeploymentPhase, DeploymentProgress } from '@/components/deployments/deploy-application/DeploymentLogsPanel';
import { ApplicationPreviewCard } from '@/components/deployments/deploy-application/ApplicationPreviewCard';
import { ManualConfigForm } from '@/components/deployments/deploy-application/ManualConfigForm';
import type { DeploymentConfig } from '@/components/deployments/deploy-application/types';
import type { Application } from '@/types';
import { Loader2, AlertTriangle, Play, XCircle, ArrowLeft, Sparkles, Wrench } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { useEffect, useState, useRef } from 'react';
import { useRouter } from 'next/navigation';

interface DeployApplicationClientProps {
  application: Application;
  authToken?: string;
  isPlaceholder?: boolean;
  mode?: 'ai' | 'manual';
}

/**
 * Client wrapper for DeployApplicationV2 component
 * Manages deployment phase and WebSocket connection for logs
 */
export function DeployApplicationClient({
  application,
  authToken,
  isPlaceholder = false,
  mode = 'ai',
}: DeployApplicationClientProps) {
  const router = useRouter();
  const [resolvedApplication, setResolvedApplication] = useState<Application>(application);
  const [isPreparingApplication, setIsPreparingApplication] = useState(isPlaceholder);
  const [prepareError, setPrepareError] = useState<string | null>(null);
  const [phase, setPhase] = useState<DeploymentPhase>('configure');
  const [selectedComponent, setSelectedComponent] = useState<string | undefined>();
  const [manualConfig, setManualConfig] = useState<DeploymentConfig>(() => {
    const prodEnv = application.environments.find(e => e.name === 'Production') || application.environments[0];
    return {
      environment: prodEnv?.name || 'Production',
      region: prodEnv?.region || 'us-east-1',
      branch: application.sourceRepo?.branch || 'main',
      deploymentType: 'auto',
      resources: { vcpu: 2, memoryGb: 4, minReplicas: 2, maxReplicas: 4 },
      buildCommand: '',
      startCommand: '',
      port: undefined,
      healthCheckPath: undefined,
      dbInstanceType: 'db.t3.micro',
      basePath: '',
      envVariables: [],
    };
  });
  const [progress, setProgress] = useState<DeploymentProgress>({
    phase: 'initializing',
    progress: 0,
    currentStep: 'Preparing deployment...',
    startTime: new Date(),
    logs: [],
  });
  const [approvalInfo, setApprovalInfo] = useState<{ deploymentId: string; reason: string; totalCost?: number } | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  // Auto-redirect to application page after successful deployment
  useEffect(() => {
    if (phase === 'completed') {
      const timer = setTimeout(() => {
        router.push(`/applications/${resolvedApplication.appId}`);
      }, 2000);
      return () => clearTimeout(timer);
    }
  }, [phase, resolvedApplication.appId, router]);
  
  const handleStartDeploy = async (component?: string) => {
    setSelectedComponent(component);
    setPhase('deploying');

    const startTime = new Date();
    setProgress({
      phase: 'initializing',
      progress: 0,
      currentStep: 'Initializing deployment...',
      startTime,
      logs: [],
    });

    try {
      let deploymentId: string;
      let deploymentUrl: string | undefined;

      const isManual = mode === 'manual';
      const deployBody: Record<string, unknown> = {
        app_id: resolvedApplication.appId,
        deployment_type: isManual ? manualConfig.deploymentType : 'auto',
        instance_type: isManual
          ? `t3.${manualConfig.resources.vcpu === 1 ? 'micro' : manualConfig.resources.vcpu === 2 ? 'small' : 'medium'}`
          : 't3.micro',
        region: isManual ? manualConfig.region : 'us-east-1',
        selected_component: component,
      };

      if (isManual) {
        deployBody.db_instance_type = manualConfig.dbInstanceType || 'db.t3.micro';
        deployBody.build_command = manualConfig.buildCommand || undefined;
        deployBody.start_command = manualConfig.startCommand || undefined;
        deployBody.port = manualConfig.port || undefined;
        deployBody.health_check_path = manualConfig.healthCheckPath || undefined;
        deployBody.base_path = manualConfig.basePath || undefined;
        deployBody.env_vars = manualConfig.envVariables.length > 0
          ? Object.fromEntries(manualConfig.envVariables.map(v => [v.key, v.value]))
          : undefined;
        deployBody.resources = {
          vcpu: manualConfig.resources.vcpu,
          memory_gb: manualConfig.resources.memoryGb,
          min_replicas: manualConfig.resources.minReplicas,
          max_replicas: manualConfig.resources.maxReplicas,
        };
      }

      // If 'fullstack_bundle', call the fullstack deployment endpoint
      if (component === 'fullstack_bundle') {
        const response = await fetch(`/api/deployments/fullstack`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          credentials: 'include',
          body: JSON.stringify({
            app_id: resolvedApplication.appId,
            deployment_type: deployBody.deployment_type,
            instance_type: deployBody.instance_type,
            db_instance_type: deployBody.db_instance_type,
            region: deployBody.region,
            build_command: deployBody.build_command,
            start_command: deployBody.start_command,
            port: deployBody.port,
            health_check_path: deployBody.health_check_path,
            base_path: deployBody.base_path,
            env_vars: deployBody.env_vars,
            resources: deployBody.resources,
          }),
        });

        if (!response.ok) {
          const error = await response.json().catch(() => ({}));
          throw new Error(error.detail || 'Fullstack deployment failed');
        }

        const deployment = await response.json();
        deploymentId = deployment.deployment_id;
        deploymentUrl = deployment.url;

        console.log('✓ Fullstack deployment started:', deploymentId);
      } else {
        // Call real deployment API with selected component
        const response = await fetch(`/api/deployments`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          credentials: 'include',
          body: JSON.stringify(deployBody),
        });

        if (!response.ok) {
          const error = await response.json().catch(() => ({}));
          throw new Error(error.detail || 'Deployment failed');
        }

        const deployment = await response.json();
        deploymentId = deployment.deployment_id;
        deploymentUrl = deployment.url;

        console.log('✓ Deployment started:', deploymentId);
        if (component) {
          console.log('  → Deploying component:', component);
        }
      }

      // Add initial deployment log entries immediately
      setProgress(prev => ({
        ...prev,
        phase: 'initializing',
        progress: 5,
        currentStep: 'Connecting to deployment pipeline...',
        logs: [
          { timestamp: new Date().toISOString(), level: 'info', message: '🚀 Deployment initiated' },
          { timestamp: new Date().toISOString(), level: 'info', message: '📡 Connecting to deployment pipeline...' },
        ],
      }));

      // Agent name mapping for display
      const agentLabels: Record<string, string> = {
        'deployment_planner': '📋 Deployment Planner',
        'security_agent': '🔒 Security Agent',
        'cost_optimizer': '💰 Cost Optimizer',
        'approval_gate': '✅ Approval Gate',
        'infrastructure_agent': '🏗️ Infrastructure Agent',
        'build_agent': '🔨 Build Agent',
        'monitoring_agent': '📊 Monitoring Agent',
        'fullstack_orchestrator': '🎯 Full-Stack Orchestrator',
      };

      // Get token from prop or fallback to cookie
      const token = authToken || document.cookie
        .split('; ')
        .find(row => row.startsWith('auth_token='))
        ?.split('=')[1];

      if (!token) {
        console.warn('No auth token available — WebSocket may not authenticate');
      }

      const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const wsHost = process.env.NEXT_PUBLIC_WS_URL?.replace(/^wss?:\/\//, '') || 'localhost:8000';
      const wsUrl = `${wsProtocol}//${wsHost}/api/ws/deployments/${deploymentId}?token=${token}`;

      console.log('→ Connecting to WebSocket:', wsUrl);

      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        console.log('✓ Connected to deployment WebSocket');
        setProgress(prev => ({
          ...prev,
          logs: [
            ...prev.logs,
            { timestamp: new Date().toISOString(), level: 'success', message: '✓ Connected to deployment pipeline' },
            { timestamp: new Date().toISOString(), level: 'info', message: '⏳ Waiting for deployment to start...' },
          ],
        }));
      };

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          console.log('📡 WebSocket message:', data);

          if (data.type === 'status_update') {
            const agentName = data.additional_data?.agent || data.agent || '';
            const agentLabel = agentLabels[agentName] || agentName;
            const stepMessage = data.current_step || data.message;

            const agentStatus = data.additional_data?.agent_status || data.agent_status || data.stage || data.status;
            let logLevel: 'info' | 'success' | 'warn' | 'error' = 'info';
            if (agentStatus === 'error' || agentStatus === 'failed') logLevel = 'error';
            else if (agentStatus === 'warning' || agentStatus === 'paused' || agentStatus === 'pending_approval') logLevel = 'warn';
            else if (agentStatus === 'validated' || agentStatus === 'approved' || agentStatus === 'complete' || agentStatus === 'configured' || agentStatus === 'estimated' || agentStatus === 'planned' || agentStatus === 'provisioned' || agentStatus === 'deployed' || agentStatus === 'built') logLevel = 'success';

            // Check for approval pause
            if (agentStatus === 'pending_approval' || agentStatus === 'paused' || stepMessage?.toLowerCase().includes('approval')) {
              const costMatch = stepMessage.match(/\$(\d+\.?\d*)/);
              setApprovalInfo({
                deploymentId: deploymentId,
                reason: stepMessage,
                totalCost: costMatch ? parseFloat(costMatch[1]) : undefined,
              });
              setPhase('deploying'); // Keep in deploying phase but show approval UI
            }

            setProgress(prev => ({
              ...prev,
              progress: data.progress ?? prev.progress,
              currentStep: stepMessage,
              phase: agentStatus === 'failed' ? 'failed' : (data.progress >= 100 ? 'completed' : prev.phase),
              logs: [
                ...prev.logs,
                {
                  timestamp: data.timestamp || new Date().toISOString(),
                  level: logLevel,
                  message: `[${agentLabel}] ${stepMessage}`,
                },
              ],
            }));

            // Handle failure from status update
            if (agentStatus === 'failed') {
              setProgress(prev => ({
                ...prev,
                phase: 'failed',
                currentStep: stepMessage,
              }));
              setPhase('failed');
              ws.close();
              return;
            }

            if (data.progress >= 100) {
              setProgress(prev => ({
                ...prev,
                phase: 'completed',
                progress: 100,
                currentStep: 'Deployment completed successfully!',
                logs: [
                  ...prev.logs,
                  {
                    timestamp: new Date().toISOString(),
                    level: 'success',
                    message: `✨ Deployment completed! URL: ${deploymentUrl || 'N/A'}`,
                  },
                ],
              }));
              setPhase('completed');
              ws.close();
            }
          } else if (data.type === 'log') {
            const rawMessage = data.message || data.line || '';
            if (rawMessage) {
              let logLevel: 'info' | 'success' | 'warn' | 'error' = 'info';
              const lower = rawMessage.toLowerCase();
              if (lower.includes('error') || lower.includes('failed') || lower.includes('✗')) logLevel = 'error';
              else if (lower.includes('warn') || lower.includes('⚠')) logLevel = 'warn';
              else if (lower.includes('success') || lower.includes('complete') || lower.includes('✓')) logLevel = 'success';

              setProgress(prev => ({
                ...prev,
                logs: [
                  ...prev.logs,
                  {
                    timestamp: data.timestamp || new Date().toISOString(),
                    level: logLevel,
                    message: rawMessage,
                  },
                ],
              }));
            }
          } else if (data.type === 'completion') {
            setProgress(prev => ({
              ...prev,
              phase: 'completed',
              progress: 100,
              currentStep: 'Deployment completed successfully!',
              logs: [
                ...prev.logs,
                {
                  timestamp: data.timestamp || new Date().toISOString(),
                  level: 'success',
                  message: `✨ Deployment completed! URL: ${deploymentUrl || 'N/A'}`,
                },
              ],
            }));
            setPhase('completed');
            ws.close();
          } else if (data.type === 'error') {
            const errorMsg = data.error_message || data.message || data.details?.error_message || 'Unknown error';
            setProgress(prev => ({
              ...prev,
              phase: 'failed',
              currentStep: `Deployment failed: ${errorMsg}`,
              logs: [
                ...prev.logs,
                {
                  timestamp: data.timestamp || new Date().toISOString(),
                  level: 'error',
                  message: `✗ ${errorMsg}`,
                },
              ],
            }));
            setPhase('failed');
            ws.close();
          }
        } catch (error) {
          console.error('Failed to parse WebSocket message:', error);
        }
      };

      ws.onerror = (error) => {
        console.error('WebSocket error:', error);
      };

      ws.onclose = () => {
        console.log('✗ Disconnected from deployment WebSocket');
        wsRef.current = null;
      };

    } catch (error: any) {
      console.error('Deployment failed:', error);

      setProgress(prev => ({
        ...prev,
        phase: 'failed',
        progress: 0,
        currentStep: `Deployment failed: ${error.message || 'Unknown error'}`,
        logs: [
          ...prev.logs,
          {
            timestamp: new Date().toISOString(),
            level: 'error',
            message: `✗ Deployment failed: ${error.message || 'Unknown error'}`,
          },
        ],
      }));

      setPhase('failed');
    }
  };

  const handleRetry = () => {
    setPhase('configure');
    setProgress({
      phase: 'initializing',
      progress: 0,
      currentStep: 'Preparing deployment...',
      startTime: new Date(),
      logs: [],
    });
  };

  const handleViewApplication = () => {
    router.push(`/applications/${resolvedApplication.appId}`);
  };

  useEffect(() => {
    if (!isPlaceholder) return;

    let attempts = 0;
    const interval = setInterval(async () => {
      attempts += 1;
      try {
        const response = await fetch(
          `/api/applications/${application.appId}`,
          {
            credentials: 'include',
            cache: 'no-store',
          }
        );

        if (response.ok) {
          const app = await response.json();
          setResolvedApplication(app);
          setIsPreparingApplication(false);
          setPrepareError(null);
          clearInterval(interval);
          return;
        }
      } catch (error) {
        console.error('Waiting for application creation:', error);
      }

      if (attempts >= 60) {
        setIsPreparingApplication(false);
        setPrepareError('We could not finish creating the application. Please try again.');
        clearInterval(interval);
      }
    }, 5000);

    return () => clearInterval(interval);
  }, [application.appId, isPlaceholder]);
  
  // Inline skeleton state for the preview card while the app is being created.
  // We don't gate the entire page on this anymore — the deploy UI
  // (chat for AI mode, manual form for manual mode) renders immediately.
  const isPreparing = isPreparingApplication;

  if (prepareError) {
    return (
      <div className="h-screen flex items-center justify-center">
        <div className="max-w-md w-full px-6 text-center space-y-4">
          <div className="w-12 h-12 rounded-full bg-[var(--status-error-bg)] flex items-center justify-center mx-auto">
            <XCircle className="h-6 w-6 text-[var(--status-error)]" />
          </div>
          <p className="text-lg font-semibold text-[var(--text-primary)]">Application setup did not finish</p>
          <p className="text-sm text-[var(--text-secondary)]">{prepareError}</p>
          <Button onClick={() => router.push('/applications')}>Back to Applications</Button>
        </div>
      </div>
    );
  }

  // While deploying / completed / failed: render stacked chat (read-only) + logs (Vercel-style)
  if (phase !== 'configure') {
    return (
      <div className="h-screen flex flex-col bg-[var(--background-primary)]">
        {/* Header */}
        <header className="flex items-center gap-3 px-6 py-3 border-b border-[var(--border-default)] bg-[var(--background-secondary)]">
          <Button variant="ghost" size="icon" onClick={() => router.push(`/applications/${resolvedApplication.appId}`)} className="h-8 w-8">
            <ArrowLeft className="h-4 w-4" />
          </Button>
          <div className="flex-1 min-w-0">
            <h1 className="text-sm font-semibold text-[var(--text-primary)] truncate">
              Deploying {resolvedApplication.name}
            </h1>
            <p className="text-xs text-[var(--text-tertiary)] truncate">{progress.currentStep}</p>
          </div>
          {/* Inline progress bar in header */}
          <div className="hidden md:flex items-center gap-2 min-w-[180px]">
            <div className="flex-1 h-1.5 bg-[var(--background-tertiary)] rounded-full overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-[var(--accent-blue)] to-[var(--accent-purple)] transition-all duration-500"
                style={{ width: `${Math.max(2, progress.progress)}%` }}
              />
            </div>
            <span className="text-xs font-mono text-[var(--text-secondary)] tabular-nums">{Math.round(progress.progress)}%</span>
          </div>
        </header>

        {/* Cost Approval Banner — themed with status-warning tokens. Compact
            single-row layout: icon + title/reason on the left, cost chip in
            the middle, action buttons hard-right. */}
        {approvalInfo && phase !== 'completed' && phase !== 'failed' && (
          <div className="px-6 py-3 border-b border-[var(--status-warning)]/30 bg-[var(--status-warning-bg)]">
            <div className="flex items-center gap-4">
              <div className="h-9 w-9 rounded-full bg-[var(--status-warning)]/15 flex items-center justify-center flex-shrink-0">
                <AlertTriangle className="h-4 w-4 text-[var(--status-warning)]" />
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <h3 className="text-sm font-semibold text-[var(--text-primary)]">Approval required</h3>
                  {approvalInfo.totalCost != null && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[var(--status-warning)]/15 text-[var(--status-warning)] text-xs font-mono tabular-nums">
                      ${approvalInfo.totalCost.toFixed(2)}/mo
                    </span>
                  )}
                </div>
                <p className="text-xs text-[var(--text-secondary)] mt-0.5 truncate">{approvalInfo.reason}</p>
              </div>
              <div className="flex items-center gap-2 flex-shrink-0">
                <Button
                  size="sm"
                  className="bg-[var(--accent-purple)] hover:bg-[var(--accent-purple)]/90 text-white"
                  onClick={async () => {
                    try {
                      const token = authToken || document.cookie.split('; ').find(row => row.startsWith('auth_token='))?.split('=')[1];
                      const res = await fetch(`/api/deployments/${approvalInfo.deploymentId}/approve`, {
                        method: 'POST',
                        headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
                        credentials: 'include',
                      });
                      if (res.ok) {
                        setApprovalInfo(null);
                        setProgress(prev => ({
                          ...prev,
                          logs: [...prev.logs, { timestamp: new Date().toISOString(), level: 'success', message: 'Approved — deployment resuming...' }],
                        }));
                      }
                    } catch { /* ignore */ }
                  }}
                >
                  <Play className="h-3.5 w-3.5" /> Approve
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  className="text-[var(--status-error)] hover:bg-[var(--status-error-bg)]"
                  onClick={async () => {
                    try {
                      const token = authToken || document.cookie.split('; ').find(row => row.startsWith('auth_token='))?.split('=')[1];
                      await fetch(`/api/deployments/${approvalInfo.deploymentId}/reject`, {
                        method: 'POST',
                        headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
                        credentials: 'include',
                      });
                      setApprovalInfo(null);
                      setPhase('failed');
                      setProgress(prev => ({
                        ...prev,
                        phase: 'failed',
                        currentStep: 'Deployment rejected by user',
                        logs: [...prev.logs, { timestamp: new Date().toISOString(), level: 'error', message: 'Deployment rejected by user' }],
                      }));
                      wsRef.current?.close();
                    } catch { /* ignore */ }
                  }}
                >
                  <XCircle className="h-3.5 w-3.5" /> Reject
                </Button>
              </div>
            </div>
          </div>
        )}

        {/* Logs panel takes the remaining space, full-bleed (Vercel style). */}
        <div className="flex-1 overflow-hidden">
          <DeploymentLogsPanel
            progress={progress}
            phase={phase}
            onViewApplication={handleViewApplication}
            onRetry={handleRetry}
          />
        </div>
      </div>
    );
  }

  // Configure phase — render either AI (V2) or Manual layout. The placeholder
  // skeleton is shown inline rather than blocking the entire page.
  if (mode === 'manual') {
    return (
      <div className="h-screen flex flex-col bg-[var(--background-primary)]">
        <header className="flex items-center justify-between px-6 py-4 border-b border-[var(--border-default)]">
          <div className="flex items-center gap-3">
            <Button variant="ghost" size="icon" onClick={() => router.back()} className="h-8 w-8">
              <ArrowLeft className="h-4 w-4" />
            </Button>
            <div>
              <h1 className="text-base font-semibold text-[var(--text-primary)] flex items-center gap-2">
                <Wrench className="h-4 w-4 text-[var(--accent-purple)]" /> Manual Deployment
              </h1>
              <p className="text-xs text-[var(--text-tertiary)]">{resolvedApplication.name}</p>
            </div>
          </div>
          <Button variant="ghost" size="sm" onClick={() => {
            const url = new URL(window.location.href);
            url.searchParams.set('mode', 'ai');
            router.replace(url.pathname + url.search);
          }}>
            <Sparkles className="h-3.5 w-3.5 mr-1" /> Switch to AI
          </Button>
        </header>
        <div className="flex-1 overflow-hidden flex">
          <aside className="w-[360px] flex-shrink-0 border-r border-[var(--border-default)] p-6 bg-[var(--background-secondary)] overflow-y-auto">
            {isPreparing ? (
              <PreviewSkeleton />
            ) : (
              <ApplicationPreviewCard application={resolvedApplication} phase={'configure'} />
            )}
          </aside>
          <main className="flex-1 overflow-y-auto p-6">
            <ManualConfigForm
              application={resolvedApplication}
              config={manualConfig}
              onConfigChange={setManualConfig}
              onStartDeploy={() => handleStartDeploy()}
              isDeploying={false}
            />
          </main>
        </div>
      </div>
    );
  }

  // AI mode — keep the existing V2 component, but show inline skeleton while the
  // application is still being created in the background.
  if (isPreparing) {
    return (
      <div className="h-screen flex flex-col bg-[var(--background-primary)]">
        <header className="flex items-center justify-between px-6 py-4 border-b border-[var(--border-default)]">
          <div className="flex items-center gap-3">
            <Button variant="ghost" size="icon" onClick={() => router.push('/applications')} className="h-8 w-8">
              <ArrowLeft className="h-4 w-4" />
            </Button>
            <div>
              <h1 className="text-base font-semibold text-[var(--text-primary)] flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-[var(--accent-purple)]" /> AI Deployment
              </h1>
              <p className="text-xs text-[var(--text-tertiary)] flex items-center gap-1">
                <Loader2 className="h-3 w-3 animate-spin" /> Creating <span className="text-[var(--text-primary)] font-medium">{resolvedApplication.name}</span>…
              </p>
            </div>
          </div>
        </header>
        <div className="flex-1 overflow-hidden flex">
          <aside className="w-[360px] flex-shrink-0 border-r border-[var(--border-default)] p-6 bg-[var(--background-secondary)]">
            <PreviewSkeleton />
          </aside>
          <main className="flex-1 p-8 space-y-4">
            <div className="h-6 w-48 rounded bg-[var(--background-tertiary)] animate-pulse" />
            <div className="h-4 w-72 rounded bg-[var(--background-tertiary)]/60 animate-pulse" />
            <div className="mt-6 space-y-3">
              <div className="h-20 rounded-xl bg-[var(--background-tertiary)]/60 animate-pulse" />
              <div className="h-20 rounded-xl bg-[var(--background-tertiary)]/40 animate-pulse" />
              <div className="h-20 rounded-xl bg-[var(--background-tertiary)]/30 animate-pulse" />
            </div>
          </main>
        </div>
      </div>
    );
  }

  return (
    <div className="h-screen">
      <DeployApplicationV2
        application={resolvedApplication}
        authToken={authToken}
        onStartDeploy={handleStartDeploy}
        isDeploying={false}
      />
    </div>
  );
}

function PreviewSkeleton() {
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <div className="h-10 w-10 rounded-lg bg-[var(--background-tertiary)] animate-pulse" />
        <div className="flex-1 space-y-2">
          <div className="h-4 w-32 rounded bg-[var(--background-tertiary)] animate-pulse" />
          <div className="h-3 w-20 rounded bg-[var(--background-tertiary)]/60 animate-pulse" />
        </div>
      </div>
      <div className="h-px bg-[var(--border-default)]" />
      <div className="space-y-2">
        <div className="h-3 w-16 rounded bg-[var(--background-tertiary)]/60 animate-pulse" />
        <div className="h-4 w-full rounded bg-[var(--background-tertiary)] animate-pulse" />
      </div>
      <div className="space-y-2">
        <div className="h-3 w-20 rounded bg-[var(--background-tertiary)]/60 animate-pulse" />
        <div className="h-4 w-3/4 rounded bg-[var(--background-tertiary)] animate-pulse" />
      </div>
    </div>
  );
}
