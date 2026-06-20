'use client';

import React from 'react';
import Link from 'next/link';
import {
  Rocket,
  ScrollText,
  Scale,
  Server,
  Settings,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import type { Application, Environment } from '@/types/application';

interface QuickActionBarProps {
  project: Application;
  environment?: Environment;
  className?: string;
  position?: 'bottom' | 'side';
}

interface QuickAction {
  id: string;
  label: string;
  icon: React.ReactNode;
  href: string;
  variant?: 'primary' | 'secondary' | 'ghost';
  ariaLabel: string;
}

/**
 * Floating quick action bar for common operations.
 * Reduces clicks by providing instant access to:
 * - Deploy (opens chat with deploy intent)
 * - View Logs
 * - Scale Resources
 * - View Infrastructure
 * - Settings
 * 
 * Accessibility features:
 * - Proper ARIA labels for all buttons
 * - Keyboard navigable
 * - Role="toolbar" for semantic grouping
 * Requirements: 13.4, 17.6
 */
export function QuickActionBar({
  project,
  environment,
  className,
  position = 'bottom',
}: QuickActionBarProps) {
  const envId = environment?.envId || project.environments[0]?.envId;
  const appId = project.appId;
  const envName = environment?.name || project.environments[0]?.name || 'default';

  const actions: QuickAction[] = [
    {
      id: 'deploy',
      label: 'Deploy',
      icon: <Rocket className="h-4 w-4" aria-hidden="true" />,
      href: `/applications/${appId}/deploy`,
      variant: 'primary',
      ariaLabel: `Deploy ${project.name} to ${envName}`,
    },
    {
      id: 'logs',
      label: 'Logs',
      icon: <ScrollText className="h-4 w-4" aria-hidden="true" />,
      href: `/deployments?appId=${appId}${envId ? `&envId=${envId}` : ''}`,
      variant: 'secondary',
      ariaLabel: `View deployment logs for ${project.name}`,
    },
    {
      id: 'scale',
      label: 'Scale',
      icon: <Scale className="h-4 w-4" aria-hidden="true" />,
      href: `/chat?appId=${appId}${envId ? `&envId=${envId}` : ''}&intent=scale`,
      variant: 'secondary',
      ariaLabel: `Scale resources for ${project.name}`,
    },
    {
      id: 'infrastructure',
      label: 'Infrastructure',
      icon: <Server className="h-4 w-4" aria-hidden="true" />,
      href: `/applications/${appId}/infrastructure${envId ? `?envId=${envId}` : ''}`,
      variant: 'secondary',
      ariaLabel: `View infrastructure for ${project.name}`,
    },
    {
      id: 'settings',
      label: 'Settings',
      icon: <Settings className="h-4 w-4" aria-hidden="true" />,
      href: `/applications/${appId}/settings`,
      variant: 'ghost',
      ariaLabel: `Open settings for ${project.name}`,
    },
  ];

  if (position === 'side') {
    return (
      <nav
        className={cn(
          "fixed right-4 top-1/2 -translate-y-1/2 z-40",
          "flex flex-col gap-2 p-2 rounded-lg",
          "bg-background-secondary/95 backdrop-blur-sm border border-border shadow-lg",
          className
        )}
        role="toolbar"
        aria-label="Quick actions"
      >
        {actions.map((action) => (
          <Link key={action.id} href={action.href}>
            <Button
              variant={action.variant || 'secondary'}
              size="icon"
              className="w-10 h-10"
              aria-label={action.ariaLabel}
            >
              {action.icon}
            </Button>
          </Link>
        ))}
      </nav>
    );
  }

  // Bottom position (default)
  return (
    <nav
      className={cn(
        "fixed bottom-4 left-1/2 -translate-x-1/2 z-40",
        "flex items-center gap-2 px-3 py-2 rounded-full",
        "bg-background-secondary/95 backdrop-blur-sm border border-border shadow-lg",
        className
      )}
      role="toolbar"
      aria-label="Quick actions"
    >
      {actions.map((action) => (
        <Link key={action.id} href={action.href}>
          <Button
            variant={action.variant || 'secondary'}
            size="sm"
            className={cn(
              "rounded-full",
              action.variant === 'primary' && "px-4"
            )}
            aria-label={action.ariaLabel}
          >
            {action.icon}
            <span className="ml-1.5 hidden sm:inline">{action.label}</span>
          </Button>
        </Link>
      ))}
    </nav>
  );
}
