'use client';

import * as React from 'react';
import Link from 'next/link';
import { Card } from '@/components/ui/card';
import type { Application } from '@/types';
import { Rocket, Plus, Settings, BarChart3, ChevronRight, Sparkles } from 'lucide-react';

export interface QuickActionsProps {
  applications: Application[];
}

export function QuickActions({ applications }: QuickActionsProps) {
  return (
    <Card padding="lg">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">
          Quick Actions
        </h2>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <QuickActionCard
          href={applications.length > 0 ? `/applications/${applications[0].appId}/deploy` : '/applications/new'}
          icon={<Rocket className="h-5 w-5" />}
          title="Deploy Application"
          description={applications.length > 0 ? 'Deploy with AI or manual config' : 'Create an app first'}
          color="blue"
          badge={applications.length > 0 ? 'AI Powered' : undefined}
        />
        <QuickActionCard
          href="/applications/new"
          icon={<Plus className="h-5 w-5" />}
          title="New Application"
          description="Set up a new project"
          color="green"
        />
        <QuickActionCard
          href="/monitoring"
          icon={<BarChart3 className="h-5 w-5" />}
          title="Monitoring"
          description="View metrics and logs"
          color="purple"
        />
        <QuickActionCard
          href="/settings"
          icon={<Settings className="h-5 w-5" />}
          title="Settings"
          description="Configure integrations"
          color="orange"
        />
      </div>

      {applications.length > 1 && (
        <DeployAppsList applications={applications} />
      )}
    </Card>
  );
}

function DeployAppsList({ applications }: { applications: Application[] }) {
  return (
    <div className="mt-4 pt-4 border-t border-[var(--border-default)]">
      <p className="text-xs text-[var(--text-tertiary)] mb-3">Deploy a specific application</p>
      <div className="flex flex-wrap gap-2">
        {applications.slice(0, 5).map((app) => (
          <Link
            key={app.appId}
            href={`/applications/${app.appId}/deploy`}
            className="flex items-center gap-2 px-3 py-1.5 rounded-full border border-[var(--border-default)] bg-[var(--background-tertiary)] text-sm text-[var(--text-secondary)] hover:border-[var(--accent-blue)] hover:text-[var(--accent-blue)] transition-colors"
          >
            <Rocket className="h-3.5 w-3.5" />
            {app.name}
          </Link>
        ))}
        {applications.length > 5 && (
          <Link
            href="/applications"
            className="flex items-center gap-1 px-3 py-1.5 text-sm text-[var(--text-tertiary)] hover:text-[var(--text-secondary)]"
          >
            +{applications.length - 5} more
            <ChevronRight className="h-3.5 w-3.5" />
          </Link>
        )}
      </div>
    </div>
  );
}


interface QuickActionCardProps {
  href: string;
  icon: React.ReactNode;
  title: string;
  description: string;
  color: 'blue' | 'green' | 'purple' | 'orange';
  badge?: string;
}

function QuickActionCard({ href, icon, title, description, color, badge }: QuickActionCardProps) {
  const colorClasses = {
    blue: { bg: 'bg-[var(--accent-blue)]/10', text: 'text-[var(--accent-blue)]', hover: 'hover:border-[var(--accent-blue)]' },
    green: { bg: 'bg-[var(--status-success)]/10', text: 'text-[var(--status-success)]', hover: 'hover:border-[var(--status-success)]' },
    purple: { bg: 'bg-[var(--accent-purple)]/10', text: 'text-[var(--accent-purple)]', hover: 'hover:border-[var(--accent-purple)]' },
    orange: { bg: 'bg-[var(--status-warning)]/10', text: 'text-[var(--status-warning)]', hover: 'hover:border-[var(--status-warning)]' },
  };
  const classes = colorClasses[color];

  return (
    <Link
      href={href}
      className={`relative flex flex-col p-4 rounded-lg border border-[var(--border-default)] bg-[var(--background-tertiary)] transition-all ${classes.hover} hover:bg-[var(--background-hover)] group`}
    >
      {badge && (
        <span className="absolute top-2 right-2 flex items-center gap-1 px-2 py-0.5 rounded-full bg-[var(--accent-purple)]/10 text-[10px] font-medium text-[var(--accent-purple)]">
          <Sparkles className="h-3 w-3" />
          {badge}
        </span>
      )}
      <div className={`w-10 h-10 rounded-lg ${classes.bg} flex items-center justify-center mb-3`}>
        <span className={classes.text}>{icon}</span>
      </div>
      <h3 className="text-sm font-medium text-[var(--text-primary)] mb-1">{title}</h3>
      <p className="text-xs text-[var(--text-tertiary)]">{description}</p>
      <ChevronRight className="absolute bottom-4 right-4 h-4 w-4 text-[var(--text-tertiary)] opacity-0 group-hover:opacity-100 transition-opacity" />
    </Link>
  );
}

QuickActions.displayName = 'QuickActions';
