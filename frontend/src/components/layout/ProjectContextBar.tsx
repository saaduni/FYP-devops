'use client';

import React from 'react';
import Link from 'next/link';
import {
  ChevronDown,
  Rocket,
  Settings,
  MessageSquare,
  CheckCircle2,
  AlertCircle,
  Loader2,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import type { Application, Environment, EnvironmentStatus } from '@/types/application';

interface ProjectContextBarProps {
  project: Application;
  environment?: Environment;
  onEnvironmentChange?: (env: Environment) => void;
  onProjectChange?: () => void;
  className?: string;
}

/**
 * Get status indicator for environment
 */
function getStatusIndicator(status: EnvironmentStatus) {
  switch (status) {
    case 'active':
      return { icon: CheckCircle2, color: 'bg-success', label: 'Active' };
    case 'deploying':
      return { icon: Loader2, color: 'bg-info', label: 'Deploying', animate: true };
    case 'failed':
      return { icon: AlertCircle, color: 'bg-error', label: 'Failed' };
    case 'stopped':
      return { icon: AlertCircle, color: 'bg-neutral', label: 'Stopped' };
    default:
      return { icon: CheckCircle2, color: 'bg-neutral', label: 'Unknown' };
  }
}

/**
 * Sticky context bar showing current project/environment.
 * Always visible when inside a project.
 * Features:
 * - Project name with dropdown to switch
 * - Production environment status indicator
 * - Quick actions: Deploy, Settings, Chat
 * Requirements: 17.4, 17.5
 */
export function ProjectContextBar({
  project,
  environment,
  onEnvironmentChange,
  onProjectChange,
  className,
}: ProjectContextBarProps) {
  const currentEnv = environment || project.environments[0];
  const statusInfo = currentEnv ? getStatusIndicator(currentEnv.status) : null;

  return (
    <div
      className={cn(
        "sticky top-[var(--header-height)] z-20 flex items-center justify-between gap-4 border-b border-border bg-background-secondary px-4 py-2 lg:px-6",
        className
      )}
    >
      {/* Left side: Project name and environment status */}
      <div className="flex items-center gap-4 min-w-0">
        {/* Project selector button */}
        <button
          onClick={onProjectChange}
          className="flex items-center gap-2 rounded-md px-2 py-1 hover:bg-background-hover transition-colors min-w-0"
        >
          <span className="text-sm font-medium text-foreground truncate max-w-[150px]">
            {project.name}
          </span>
          <ChevronDown className="h-4 w-4 text-foreground-tertiary flex-shrink-0" />
        </button>

        {/* Divider */}
        <div className="h-5 w-px bg-border hidden sm:block" />

        {/* Production environment indicator */}
        {currentEnv && (
          <div className="flex items-center gap-2 text-sm">
            <span
              className={cn(
                "h-2 w-2 rounded-full",
                statusInfo?.color,
                statusInfo?.animate && "animate-pulse"
              )}
            />
            <span className="text-foreground-secondary">
              Production
            </span>
          </div>
        )}
      </div>

      {/* Right side: Quick actions */}
      <div className="flex items-center gap-2">
        {/* Status badge */}
        {statusInfo && (
          <div className="hidden md:flex items-center gap-1.5 px-2 py-1 rounded-md bg-background-tertiary text-xs">
            {statusInfo.animate ? (
              <Loader2 className="h-3 w-3 text-info animate-spin" />
            ) : (
              <statusInfo.icon className={cn("h-3 w-3", `text-${statusInfo.color.replace('bg-', '')}`)} />
            )}
            <span className="text-foreground-secondary">{statusInfo.label}</span>
          </div>
        )}

        {/* Quick action buttons */}
        <div className="flex items-center gap-1">
          <Link href={`/chat?appId=${project.appId}${currentEnv ? `&envId=${currentEnv.envId}` : ''}`}>
            <Button variant="ghost" size="sm" className="hidden sm:flex">
              <MessageSquare className="h-4 w-4 mr-1.5" />
              Chat
            </Button>
            <Button variant="ghost" size="icon" className="sm:hidden">
              <MessageSquare className="h-4 w-4" />
            </Button>
          </Link>

          <Link href={`/applications/${project.appId}/settings`}>
            <Button variant="ghost" size="sm" className="hidden sm:flex">
              <Settings className="h-4 w-4 mr-1.5" />
              Settings
            </Button>
            <Button variant="ghost" size="icon" className="sm:hidden">
              <Settings className="h-4 w-4" />
            </Button>
          </Link>

          <Link href={`/applications/${project.appId}/deploy`}>
            <Button variant="primary" size="sm">
              <Rocket className="h-4 w-4 sm:mr-1.5" />
              <span className="hidden sm:inline">Deploy</span>
            </Button>
          </Link>
        </div>
      </div>
    </div>
  );
}
