'use client';

import React from 'react';
import Link from 'next/link';
import {
  FolderKanban,
  Plus,
  Clock,
  Server,
  CheckCircle2,
  AlertCircle,
  Loader2,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { Card } from '@/components/ui/card';
import type { Application, EnvironmentStatus } from '@/types/application';

interface ProjectSelectorProps {
  projects: Application[];
  selectedProject?: Application;
  onSelect?: (project: Application) => void;
  className?: string;
}

/**
 * Get status icon and color for environment status
 */
function getStatusIndicator(status: EnvironmentStatus) {
  switch (status) {
    case 'active':
      return { icon: CheckCircle2, color: 'text-success' };
    case 'deploying':
      return { icon: Loader2, color: 'text-info', animate: true };
    case 'failed':
      return { icon: AlertCircle, color: 'text-error' };
    case 'stopped':
      return { icon: AlertCircle, color: 'text-neutral' };
    default:
      return { icon: Server, color: 'text-neutral' };
  }
}

/**
 * Get overall project status from environments
 */
function getProjectStatus(project: Application): EnvironmentStatus {
  const envStatuses = project.environments.map(e => e.status);
  if (envStatuses.includes('deploying')) return 'deploying';
  if (envStatuses.includes('failed')) return 'failed';
  if (envStatuses.every(s => s === 'active')) return 'active';
  if (envStatuses.every(s => s === 'stopped')) return 'stopped';
  return 'active';
}

/**
 * Format relative time
 */
function formatRelativeTime(dateString: string): string {
  const date = new Date(dateString);
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffMins = Math.floor(diffMs / 60000);
  const diffHours = Math.floor(diffMins / 60);
  const diffDays = Math.floor(diffHours / 24);

  if (diffMins < 1) return 'Just now';
  if (diffMins < 60) return `${diffMins}m ago`;
  if (diffHours < 24) return `${diffHours}h ago`;
  if (diffDays < 7) return `${diffDays}d ago`;
  return date.toLocaleDateString();
}

/**
 * Big block project selector grid.
 * Displayed prominently on dashboard and accessible via header dropdown.
 * Features:
 * - Large clickable cards (not small sidebar items)
 * - Project icon/avatar
 * - Quick stats (environments, last deploy)
 * - Status indicator
 * - "New Project" card always visible
 * Requirements: 17.1, 17.2
 */
export function ProjectSelector({
  projects,
  selectedProject,
  onSelect,
  className,
}: ProjectSelectorProps) {
  return (
    <div className={cn("grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4", className)}>
      {/* Project cards */}
      {projects.map((project) => {
        const status = getProjectStatus(project);
        const StatusIcon = getStatusIndicator(status).icon;
        const statusColor = getStatusIndicator(status).color;
        const isAnimated = getStatusIndicator(status).animate;
        const isSelected = selectedProject?.appId === project.appId;

        return (
          <Card
            key={project.appId}
            hover
            padding="none"
            className={cn(
              "cursor-pointer overflow-hidden transition-all",
              isSelected && "ring-2 ring-accent-blue"
            )}
            onClick={() => onSelect?.(project)}
          >
            <div className="p-5">
              {/* Header with icon and status */}
              <div className="flex items-start justify-between mb-3">
                <div className="flex h-12 w-12 items-center justify-center rounded-lg bg-background-tertiary">
                  <FolderKanban className="h-6 w-6 text-foreground-secondary" />
                </div>
                <div className={cn("flex items-center gap-1", statusColor)}>
                  <StatusIcon className={cn("h-4 w-4", isAnimated && "animate-spin")} />
                  <span className="text-xs font-medium capitalize">{status}</span>
                </div>
              </div>

              {/* Project name and description */}
              <h3 className="text-base font-semibold text-foreground truncate">
                {project.name}
              </h3>
              {project.description && (
                <p className="mt-1 text-sm text-foreground-secondary line-clamp-2">
                  {project.description}
                </p>
              )}

              {/* Stats */}
              <div className="mt-4 flex items-center gap-4 text-xs text-foreground-tertiary">
                <div className="flex items-center gap-1">
                  <Server className="h-3.5 w-3.5" />
                  <span>{project.environments.length} env{project.environments.length !== 1 ? 's' : ''}</span>
                </div>
                <div className="flex items-center gap-1">
                  <Clock className="h-3.5 w-3.5" />
                  <span>{formatRelativeTime(project.updatedAt)}</span>
                </div>
              </div>

              {/* Tech stack badge */}
              <div className="mt-3">
                <span className="inline-flex items-center rounded-md bg-background-tertiary px-2 py-1 text-xs font-medium text-foreground-secondary">
                  {project.techStack}
                </span>
              </div>
            </div>
          </Card>
        );
      })}

      {/* New Project card */}
      <Link href="/applications/new">
        <Card
          hover
          padding="none"
          className="cursor-pointer overflow-hidden h-full min-h-[180px] border-dashed"
        >
          <div className="flex h-full flex-col items-center justify-center p-5 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-lg bg-background-tertiary mb-3">
              <Plus className="h-6 w-6 text-foreground-secondary" />
            </div>
            <h3 className="text-base font-semibold text-foreground">
              New Project
            </h3>
            <p className="mt-1 text-sm text-foreground-secondary">
              Create a new application
            </p>
          </div>
        </Card>
      </Link>
    </div>
  );
}
