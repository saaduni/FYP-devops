'use client';

import * as React from 'react';
import { Bot, User, Loader2, Send, Sparkles, RefreshCw } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import type { Application } from '@/types';
import { wsManager } from '@/lib/websocket';
import { analyzeApplicationCode, getApplicationAnalysis } from '@/lib/actions/applications';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  agent?: string;
  intent?: string;  // Intent classification from backend
  timestamp: string;
}

interface DeploymentChatInterfaceProps {
  application: Application;
  onConfigGenerated?: (config: any) => void;
  onStartDeploy?: () => void;
  isDeploying?: boolean;
  authToken?: string;
  showDeployButton?: boolean;
  systemPrompt?: string;
  selectedComponent?: string;
  sessionId: string;
}

const AGENTS = [
  { id: 'infrastructure_architect', name: 'Infrastructure Architect', color: 'blue' },
  { id: 'cost_optimizer', name: 'Cost Optimizer', color: 'green' },
  { id: 'security_auditor', name: 'Security Auditor', color: 'red' },
  { id: 'performance_analyst', name: 'Performance Analyst', color: 'purple' },
  { id: 'deployment_specialist', name: 'Deployment Specialist', color: 'orange' },
];

export function DeploymentChatInterface({
  application,
  onConfigGenerated,
  onStartDeploy,
  isDeploying = false,
  authToken,
  showDeployButton = true,
  systemPrompt,
  selectedComponent,
  sessionId,
}: DeploymentChatInterfaceProps) {
  const [messages, setMessages] = React.useState<Message[]>([]);
  const [input, setInput] = React.useState('');
  const [isConnected, setIsConnected] = React.useState(false);
  const [isWaiting, setIsWaiting] = React.useState(false);
  const [activeAgent, setActiveAgent] = React.useState<string | null>(null);
  const [isAnalyzing, setIsAnalyzing] = React.useState(true);
  const [analysisComplete, setAnalysisComplete] = React.useState(false);
  const [analysisError, setAnalysisError] = React.useState<string | null>(null);
  const [analysisProgress, setAnalysisProgress] = React.useState<string>('Initializing...');
  const messagesEndRef = React.useRef<HTMLDivElement>(null);
  const wsKeyRef = React.useRef<string | null>(null);
  const hasStartedAnalysis = React.useRef(false);

  // Auto-scroll to bottom only when a *new* message arrives or waiting state
  // toggles — not on every streaming token. Use 'auto' (instant) to avoid the
  // jittery half-scroll that 'smooth' produces when content height grows fast.
  React.useEffect(() => {
    const el = messagesEndRef.current;
    if (!el) return;
    el.scrollIntoView({ behavior: 'auto', block: 'end' });
  }, [messages.length, isWaiting]);

  // Auto-analyze code on mount
  React.useEffect(() => {
    const performAnalysis = async () => {
      // Only run once
      if (hasStartedAnalysis.current) return;
      hasStartedAnalysis.current = true;

      // Skip analysis for non-GitHub sources
      if (application.sourceType !== 'github') {
        setIsAnalyzing(false);
        setAnalysisComplete(true);
        return;
      }

      try {
        // Check if analysis already exists
        setAnalysisProgress('Checking for existing analysis...');
        const existingAnalysis = await getApplicationAnalysis(application.appId);
        
        if (existingAnalysis.success && existingAnalysis.data) {
          // Analysis exists, skip to chat
          setAnalysisProgress('Analysis found!');
          await new Promise(resolve => setTimeout(resolve, 500));
          setIsAnalyzing(false);
          setAnalysisComplete(true);
          return;
        }

        // No analysis exists, perform new analysis
        setAnalysisProgress('Connecting to GitHub...');
        await new Promise(resolve => setTimeout(resolve, 800));
        
        setAnalysisProgress('Fetching repository files...');
        await new Promise(resolve => setTimeout(resolve, 1000));
        
        setAnalysisProgress('Analyzing code structure...');
        const result = await analyzeApplicationCode(application.appId);
        
        if (result.success) {
          setAnalysisProgress('Detecting framework and dependencies...');
          await new Promise(resolve => setTimeout(resolve, 800));
          
          setAnalysisProgress('Extracting build configuration...');
          await new Promise(resolve => setTimeout(resolve, 600));
          
          setAnalysisProgress('Analysis complete!');
          await new Promise(resolve => setTimeout(resolve, 500));
          
          setAnalysisComplete(true);
          setIsAnalyzing(false);
        } else {
          setAnalysisError(result.error || 'Failed to analyze code');
          setIsAnalyzing(false);
        }
      } catch (error) {
        console.error('Analysis error:', error);
        setAnalysisError('An unexpected error occurred during analysis');
        setIsAnalyzing(false);
      }
    };

    performAnalysis();
  }, [application.appId, application.sourceType]);

  // Connect to WebSocket only after analysis is complete
  React.useEffect(() => {
    if (!analysisComplete) return;

    const token = document.cookie
      .split('; ')
      .find(row => row.startsWith('auth_token='))
      ?.split('=')[1];

    const key = wsManager.connectChat(sessionId, token || '', {
      onMessage: (message) => {
        const intent = (message.metadata as any)?.intent;
        const agent = (message.metadata as any)?.agent;
        
        setMessages(prev => [...prev, {
          id: message.messageId,
          role: 'assistant',
          content: message.content,
          agent: agent,
          intent: intent,
          timestamp: message.createdAt,
        }]);
        setIsWaiting(false);
        setActiveAgent(null);
      },
      onAgentStatus: (data) => {
        setActiveAgent(data.agent);
      },
      onConnect: () => {
        setIsConnected(true);
        // Send initial context message after a short delay
        setTimeout(() => {
          sendContextMessage();
        }, 500);
      },
      onDisconnect: () => {
        setIsConnected(false);
      },
      onError: (error) => {
        console.error('WebSocket error:', error);
      },
    });

    wsKeyRef.current = key;

    return () => {
      if (wsKeyRef.current) {
        wsManager.disconnect(wsKeyRef.current);
      }
    };
  }, [sessionId, analysisComplete]);

  const sendContextMessage = () => {
    if (!wsKeyRef.current || !wsManager.isConnected(wsKeyRef.current)) return;

    const githubUrl = application.sourceRepo 
      ? `https://github.com/${application.sourceRepo.owner}/${application.sourceRepo.repo}`
      : null;
    const productionEnv = application.environments.find((env) => env.name === 'Production') || application.environments[0];

    const hiddenDeploymentPrompt = systemPrompt || `You are the deployment agent for this application.
Your first response must recommend the most cost-efficient production-ready AWS infrastructure in exactly one clear recommendation.
You must explicitly name the AWS services being used and describe the architecture flow.
If the codebase uses an external managed database (for example Supabase), do NOT recommend Aurora, RDS, or DynamoDB.
Prioritize the cheapest viable architecture first (static hosting or serverless before always-on containers/VMs).
Do not ask follow-up questions unless the user explicitly asks one first.`;

    const kickoffMessage = selectedComponent
      ? `Recommend the most cost-efficient AWS infrastructure for the selected component "${selectedComponent}" in one clear recommendation.`
      : 'Recommend the most cost-efficient AWS infrastructure for this application in one clear recommendation.';

    wsManager.send(wsKeyRef.current, {
      type: 'message',
      content: kickoffMessage,
      session_id: sessionId,
      context: {
        type: 'deployment',
        selectedComponent,
        deploymentPrompt: hiddenDeploymentPrompt,
        autoRecommendFirst: true,
        deploymentSettings: productionEnv ? {
          region: productionEnv.region,
          desiredResources: productionEnv.desiredResources,
        } : undefined,
        application: {
          appId: application.appId,
          name: application.name,
          sourceType: application.sourceType,
          sourceRepo: application.sourceRepo,
          githubUrl: githubUrl,
          techStack: application.techStack,
        },
      },
    });

    setMessages([{
      id: `user-${Date.now()}`,
      role: 'user',
      content: kickoffMessage,
      timestamp: new Date().toISOString(),
    }]);
    setIsWaiting(true);
  };

  const handleSend = () => {
    if (!input.trim() || !isConnected || isWaiting) return;

    const userMessage: Message = {
      id: `user-${Date.now()}`,
      role: 'user',
      content: input,
      timestamp: new Date().toISOString(),
    };

    setMessages(prev => [...prev, userMessage]);
    setInput('');
    setIsWaiting(true);

    if (wsKeyRef.current && wsManager.isConnected(wsKeyRef.current)) {
      wsManager.send(wsKeyRef.current, {
        type: 'message',
        content: input,
        session_id: sessionId,
        context: {
          type: 'deployment',
          application: {
            appId: application.appId,
            name: application.name,
          },
        },
      });
    }
  };

  const handleAnalyzeCode = async () => {
    setIsAnalyzing(true);
    setAnalysisError(null);
    setAnalysisProgress('Re-analyzing code...');
    
    const result = await analyzeApplicationCode(application.appId);
    
    if (result.success) {
      setAnalysisProgress('Analysis complete!');
      await new Promise(resolve => setTimeout(resolve, 500));
      setIsAnalyzing(false);
      setAnalysisComplete(true);
      
      // Reconnect to refresh context
      if (wsKeyRef.current) {
        wsManager.disconnect(wsKeyRef.current);
      }
    } else {
      setAnalysisError(result.error || 'Failed to analyze code');
      setIsAnalyzing(false);
    }
  };

  const handleSkipAnalysis = () => {
    setIsAnalyzing(false);
    setAnalysisComplete(true);
    setAnalysisError(null);
  };

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const getAgentColor = (agentId: string) => {
    const agent = AGENTS.find(a => a.id === agentId);
    return agent?.color || 'purple';
  };

  const getAgentName = (agentId: string) => {
    const agent = AGENTS.find(a => a.id === agentId);
    return agent?.name || 'AI Agent';
  };

  return (
    <div className="flex flex-col h-full min-h-0">
      {/* Stable header — always rendered to prevent layout shift between
          analyzing/error/ready states. */}
      <div className="px-6 py-3 border-b border-[var(--border-default)] flex-shrink-0">
        <div className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-2 min-w-0">
            <Sparkles className="h-4 w-4 text-[var(--accent-purple)] flex-shrink-0" />
            <h3 className="text-sm font-medium text-[var(--text-primary)] truncate">
              AI Deployment Assistant
            </h3>
            {isAnalyzing ? (
              <Badge variant="neutral" className="text-[10px]">
                <Loader2 className="h-2.5 w-2.5 animate-spin mr-1" />
                {analysisProgress}
              </Badge>
            ) : analysisComplete && !analysisError ? (
              <Badge variant="success" className="text-[10px]">Code analyzed</Badge>
            ) : null}
          </div>
          <div className="flex items-center gap-3 flex-shrink-0">
            {application.sourceType === 'github' && analysisComplete && (
              <Button
                variant="ghost"
                size="sm"
                onClick={handleAnalyzeCode}
                disabled={isAnalyzing}
                className="text-xs h-7"
              >
                <RefreshCw className="h-3 w-3" />
                Re-analyze
              </Button>
            )}
            <div className="flex items-center gap-1.5">
              <span className={`w-1.5 h-1.5 rounded-full ${isConnected ? 'bg-[var(--status-success)]' : 'bg-[var(--status-neutral)]'}`} />
              <span className="text-[11px] text-[var(--text-tertiary)]">
                {isConnected ? 'Connected' : isAnalyzing ? 'Waiting' : 'Connecting…'}
              </span>
            </div>
          </div>
        </div>
        {/* Indeterminate progress strip while analyzing — thin, doesn't shift layout. */}
        {isAnalyzing && (
          <div className="mt-2 h-0.5 bg-[var(--background-tertiary)] rounded-full overflow-hidden">
            <div className="h-full w-1/3 bg-gradient-to-r from-[var(--accent-purple)] to-[var(--accent-blue)] rounded-full animate-pulse" />
          </div>
        )}
      </div>

      {/* Show error screen if analysis failed */}
      {!isAnalyzing && analysisError && (
        <div className="flex-1 flex items-center justify-center">
          <div className="max-w-md w-full px-6 text-center">
            <div className="w-16 h-16 rounded-full bg-[var(--status-error)]/10 flex items-center justify-center mx-auto mb-4">
              <RefreshCw className="h-8 w-8 text-[var(--status-error)]" />
            </div>
            <h2 className="text-xl font-semibold text-[var(--text-primary)] mb-2">
              Analysis Failed
            </h2>
            <p className="text-[var(--text-secondary)] mb-6">
              {analysisError}
            </p>
            <div className="flex gap-3 justify-center">
              <Button
                onClick={handleAnalyzeCode}
                className="bg-[var(--accent-purple)] hover:bg-[var(--accent-purple)]/90"
              >
                <RefreshCw className="h-4 w-4" />
                Retry Analysis
              </Button>
              <Button
                onClick={handleSkipAnalysis}
                variant="ghost"
              >
                Skip & Continue
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Chat body — always rendered when not in error state, so the layout
          stays stable across analyzing -> ready transitions. */}
      {!analysisError && (
        <>
          {/* Messages */}
          <div className="flex-1 overflow-y-auto overflow-x-hidden p-6 space-y-4 min-h-0">
            {messages.length === 0 && !isWaiting && (
              <div className="flex flex-col items-center justify-center h-full text-center">
                <div className="w-14 h-14 rounded-2xl bg-[var(--accent-purple)]/10 flex items-center justify-center mb-4">
                  {isAnalyzing ? (
                    <Loader2 className="h-6 w-6 text-[var(--accent-purple)] animate-spin" />
                  ) : (
                    <Sparkles className="h-6 w-6 text-[var(--accent-purple)]" />
                  )}
                </div>
                <p className="text-sm font-medium text-[var(--text-primary)] mb-2">
                  {isAnalyzing ? 'Analyzing your code…' : 'AI Deployment Assistant'}
                </p>
                <p className="text-xs text-[var(--text-tertiary)] max-w-md">
                  {isAnalyzing
                    ? 'Detecting framework, dependencies, build & start commands. The chat will start automatically when ready.'
                    : "I've analyzed your code. Five specialized agents are ready to plan infrastructure, cost, security, performance, and deployment."}
                </p>
              </div>
            )}

            {messages.map((message) => (
              <div
                key={message.id}
                className={`flex ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                <div className={`flex items-end gap-2 max-w-[80%] ${message.role === 'user' ? 'flex-row-reverse' : 'flex-row'}`}>
                  <div className={`flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center ${
                    message.role === 'user'
                      ? 'bg-[var(--accent-blue)]'
                      : 'bg-gradient-to-br from-[var(--accent-purple)] to-[var(--accent-blue)]'
                  }`}>
                    {message.role === 'user' ? (
                      <User className="h-4 w-4 text-white" />
                    ) : (
                      <Bot className="h-4 w-4 text-white" />
                    )}
                  </div>
                  <div>
                    {message.agent && (
                      <Badge
                        variant="neutral"
                        className="mb-1 text-xs"
                        style={{
                          backgroundColor: `var(--accent-${getAgentColor(message.agent)})/10`,
                          color: `var(--accent-${getAgentColor(message.agent)})`,
                        }}
                      >
                        {getAgentName(message.agent)}
                      </Badge>
                    )}
                    {message.intent && (
                      <Badge
                        variant="neutral"
                        className="mb-1 ml-2 text-xs"
                      >
                        {message.intent === 'deployment_spec' && '📋 Deployment Spec'}
                        {message.intent === 'deployment_spec_and_answer' && '📋 Deployment Spec + Answer'}
                        {message.intent === 'question_answer' && '💬 Answer'}
                        {message.intent === 'general' && '💭 General'}
                      </Badge>
                    )}
                    <div className={`px-4 py-3 rounded-2xl ${
                      message.role === 'user'
                        ? 'rounded-br-md bg-[var(--accent-blue)] text-white'
                        : 'rounded-bl-md bg-[var(--background-secondary)] border border-[var(--border-default)] text-[var(--text-primary)]'
                    }`}>
                      {message.role === 'user' ? (
                        <p className="text-sm whitespace-pre-wrap">{message.content}</p>
                      ) : (
                        <>
                          <div className="text-sm markdown-content">
                            <ReactMarkdown 
                              remarkPlugins={[remarkGfm]}
                              components={{
                                p: ({node, ...props}) => <p className="my-2 leading-relaxed" {...props} />,
                                strong: ({node, ...props}) => <strong className="font-semibold text-[var(--text-primary)]" {...props} />,
                                em: ({node, ...props}) => <em className="italic" {...props} />,
                                code: ({node, inline, ...props}: any) => 
                                  inline ? (
                                    <code className="px-1.5 py-0.5 rounded bg-[var(--background-tertiary)] text-[var(--accent-purple)] text-xs font-mono" {...props} />
                                  ) : (
                                    <code className="block p-3 rounded-lg bg-[var(--background-tertiary)] text-xs font-mono overflow-x-auto my-2" {...props} />
                                  ),
                                pre: ({node, ...props}) => <pre className="my-2" {...props} />,
                                ul: ({node, ...props}) => <ul className="my-2 ml-4 list-disc space-y-1" {...props} />,
                                ol: ({node, ...props}) => <ol className="my-2 ml-4 list-decimal space-y-1" {...props} />,
                                li: ({node, ...props}) => <li className="leading-relaxed" {...props} />,
                                h1: ({node, ...props}) => <h1 className="text-lg font-semibold mt-4 mb-2" {...props} />,
                                h2: ({node, ...props}) => <h2 className="text-base font-semibold mt-3 mb-2" {...props} />,
                                h3: ({node, ...props}) => <h3 className="text-sm font-semibold mt-3 mb-1" {...props} />,
                                blockquote: ({node, ...props}) => <blockquote className="border-l-4 border-[var(--accent-purple)] pl-4 my-2 italic text-[var(--text-secondary)]" {...props} />,
                                table: ({node, ...props}) => <div className="overflow-x-auto my-2"><table className="min-w-full border-collapse" {...props} /></div>,
                                th: ({node, ...props}) => <th className="border border-[var(--border-default)] px-3 py-2 bg-[var(--background-tertiary)] font-semibold text-left" {...props} />,
                                td: ({node, ...props}) => <td className="border border-[var(--border-default)] px-3 py-2" {...props} />,
                              }}
                            >
                              {message.content.replace(/DEPLOY_READY/g, '')}
                            </ReactMarkdown>
                          </div>
                          {showDeployButton && onStartDeploy && (
                            <div className="mt-4 pt-4 border-t border-[var(--border-default)]">
                              <Button
                                onClick={onStartDeploy}
                                disabled={isDeploying}
                                className="w-full bg-gradient-to-r from-[var(--accent-purple)] to-[var(--accent-blue)] hover:opacity-90 text-white font-medium"
                                size="lg"
                              >
                                {isDeploying ? (
                                  <>
                                    <Loader2 className="h-4 w-4 animate-spin" />
                                    Deploying...
                                  </>
                                ) : (
                                  <>
                                    <Sparkles className="h-4 w-4" />
                                    Deploy Now
                                  </>
                                )}
                              </Button>
                            </div>
                          )}
                        </>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            ))}

            {isWaiting && (
              <div className="flex justify-start">
                <div className="flex items-end gap-2 max-w-[80%]">
                  <div className="flex-shrink-0 w-8 h-8 rounded-full bg-gradient-to-br from-[var(--accent-purple)] to-[var(--accent-blue)] flex items-center justify-center">
                    <Bot className="h-4 w-4 text-white" />
                  </div>
                  <div>
                    {activeAgent && (
                      <Badge
                        variant="neutral"
                        className="mb-1 text-xs"
                        style={{
                          backgroundColor: `var(--accent-${getAgentColor(activeAgent)})/10`,
                          color: `var(--accent-${getAgentColor(activeAgent)})`,
                        }}
                      >
                        {getAgentName(activeAgent)}
                      </Badge>
                    )}
                    <div className="px-4 py-3 rounded-2xl rounded-bl-md bg-[var(--background-secondary)] border border-[var(--border-default)]">
                      <div className="flex items-center gap-2">
                        <Loader2 className="h-4 w-4 animate-spin text-[var(--accent-purple)]" />
                        <span className="text-sm text-[var(--text-secondary)]">
                          {activeAgent ? `${getAgentName(activeAgent)} is thinking...` : 'AI is thinking...'}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Input — always-visible, fixed-height, no resize so layout is stable. */}
          <div className="p-4 border-t border-[var(--border-default)] flex-shrink-0 bg-[var(--background-primary)]">
            <div className="flex gap-2 items-end">
              <textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyPress={handleKeyPress}
                placeholder={isAnalyzing ? 'Waiting for code analysis to finish…' : isConnected ? 'Ask about deployment configuration…' : 'Connecting…'}
                disabled={isAnalyzing || !isConnected || isWaiting || isDeploying}
                rows={2}
                className="flex-1 rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] px-4 py-3 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)] resize-none focus:outline-none focus:ring-2 focus:ring-[var(--accent-purple)] disabled:opacity-60"
                style={{ minHeight: 64, maxHeight: 64 }}
              />
              <Button
                onClick={handleSend}
                disabled={!input.trim() || isAnalyzing || !isConnected || isWaiting || isDeploying}
                className="h-16 bg-[var(--accent-purple)] hover:bg-[var(--accent-purple)]/90"
              >
                <Send className="h-4 w-4" />
              </Button>
            </div>
            <p className="text-[11px] text-[var(--text-tertiary)] mt-1.5">
              Press Enter to send, Shift+Enter for new line
            </p>
          </div>
        </>
      )}
    </div>
  );
}
