'use client';

import React from 'react';
import { Bot, Brain, Search, FileCode, Sparkles, Shield, DollarSign, Cpu, BarChart3 } from 'lucide-react';
import { cn } from '@/lib/utils';
import type { AIActivityStage } from '@/types';

interface AIThinkingIndicatorProps {
  stage: AIActivityStage;
  context?: string;
  className?: string;
}

/**
 * AI activity indicator showing current LangGraph agent and processing stage.
 * Displays animated indicator with the active agent name and contextual messages.
 * Requirements: 16.1
 */
export function AIThinkingIndicator({
  stage,
  context,
  className,
}: AIThinkingIndicatorProps) {
  if (stage === 'idle') {
    return null;
  }

  const stageConfig = getStageConfig(stage);

  return (
    <div
      className={cn(
        'flex items-start gap-3 p-4 rounded-lg bg-[var(--background-secondary)] border border-[var(--border-default)]',
        className
      )}
    >
      {/* Animated icon */}
      <div className={cn(
        'flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center',
        stageConfig.gradient
      )}>
        <stageConfig.icon className="h-4 w-4 text-white animate-pulse" />
      </div>

      {/* Content */}
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          {stageConfig.agentLabel && (
            <span className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-blue)] bg-[var(--accent-blue)]/10 px-2 py-0.5 rounded-full">
              {stageConfig.agentLabel}
            </span>
          )}
          <span className="text-sm font-medium text-[var(--text-primary)]">
            {stageConfig.title}
          </span>
          <ThinkingDots />
        </div>
        <p className="text-sm text-[var(--text-secondary)] mt-1">
          {context || stageConfig.message}
        </p>
      </div>
    </div>
  );
}

/**
 * Animated thinking dots
 */
function ThinkingDots() {
  return (
    <span className="inline-flex gap-1">
      <span className="w-1.5 h-1.5 rounded-full bg-[var(--text-tertiary)] animate-bounce [animation-delay:0ms]" />
      <span className="w-1.5 h-1.5 rounded-full bg-[var(--text-tertiary)] animate-bounce [animation-delay:150ms]" />
      <span className="w-1.5 h-1.5 rounded-full bg-[var(--text-tertiary)] animate-bounce [animation-delay:300ms]" />
    </span>
  );
}

/**
 * Get configuration for each AI activity stage.
 * Each stage maps to a LangGraph agent with a unique icon, gradient, and label.
 */
function getStageConfig(stage: AIActivityStage): {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  message: string;
  agentLabel: string | null;
  gradient: string;
} {
  switch (stage) {
    case 'thinking':
      return {
        icon: Brain,
        title: 'Thinking',
        message: 'Processing your request...',
        agentLabel: null,
        gradient: 'bg-gradient-to-br from-[var(--accent-purple)] to-[var(--accent-blue)]',
      };
    case 'analyzing_requirements':
      return {
        icon: Search,
        title: 'Analyzing Requirements',
        message: 'Analyzing your requirements and identifying intent...',
        agentLabel: 'Intent Analyzer',
        gradient: 'bg-gradient-to-br from-indigo-500 to-blue-500',
      };
    case 'checking_infrastructure':
      return {
        icon: Cpu,
        title: 'Checking Infrastructure',
        message: 'Reviewing current infrastructure state...',
        agentLabel: 'Infrastructure Agent',
        gradient: 'bg-gradient-to-br from-cyan-500 to-teal-500',
      };
    case 'building_terraform':
      return {
        icon: FileCode,
        title: 'Building Configuration',
        message: 'Building Terraform configuration...',
        agentLabel: 'Infrastructure Agent',
        gradient: 'bg-gradient-to-br from-violet-500 to-purple-500',
      };
    case 'validating_security':
      return {
        icon: Shield,
        title: 'Validating Security',
        message: 'Reviewing security requirements and policies...',
        agentLabel: 'Security Agent',
        gradient: 'bg-gradient-to-br from-emerald-500 to-green-500',
      };
    case 'estimating_costs':
      return {
        icon: DollarSign,
        title: 'Estimating Costs',
        message: 'Calculating cost estimates and optimizations...',
        agentLabel: 'Cost Optimizer',
        gradient: 'bg-gradient-to-br from-amber-500 to-orange-500',
      };
    case 'generating_plan':
      return {
        icon: FileCode,
        title: 'Generating Plan',
        message: 'Generating deployment plan with recommended resources...',
        agentLabel: 'Deployment Planner',
        gradient: 'bg-gradient-to-br from-rose-500 to-pink-500',
      };
    case 'awaiting_approval':
      return {
        icon: Sparkles,
        title: 'Ready for Review',
        message: 'Plan is ready for your approval.',
        agentLabel: 'Approval Gate',
        gradient: 'bg-gradient-to-br from-yellow-500 to-amber-500',
      };
    default:
      return {
        icon: Bot,
        title: 'Processing',
        message: 'Working on your request...',
        agentLabel: null,
        gradient: 'bg-gradient-to-br from-[var(--accent-purple)] to-[var(--accent-blue)]',
      };
  }
}

export default AIThinkingIndicator;
