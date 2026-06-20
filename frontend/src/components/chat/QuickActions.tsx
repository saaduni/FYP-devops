'use client';

import React from 'react';
import {
  Rocket,
  ArrowUpCircle,
  DollarSign,
  RotateCcw,
  Activity,
  Settings,
  Server,
  Shield,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import type { QuickAction } from '@/types';

interface QuickActionsProps {
  onSelect: (action: QuickAction) => void;
  className?: string;
  compact?: boolean;
}

/**
 * Default quick actions for common operations
 */
const DEFAULT_QUICK_ACTIONS: QuickAction[] = [
  {
    id: 'deploy',
    label: 'Deploy',
    icon: 'rocket',
    prompt: 'Deploy my application to production',
  },
  {
    id: 'scale',
    label: 'Scale',
    icon: 'arrow-up',
    prompt: 'Scale up my resources to handle more traffic',
  },
  {
    id: 'costs',
    label: 'Costs',
    icon: 'dollar',
    prompt: 'Show me the current infrastructure costs',
  },
  {
    id: 'rollback',
    label: 'Rollback',
    icon: 'rotate',
    prompt: 'Rollback to the previous deployment',
  },
];

/**
 * Extended quick actions for power users
 */
const EXTENDED_QUICK_ACTIONS: QuickAction[] = [
  {
    id: 'status',
    label: 'Status',
    icon: 'activity',
    prompt: 'Show me the current deployment status',
  },
  {
    id: 'infrastructure',
    label: 'Infrastructure',
    icon: 'server',
    prompt: 'Show me the current infrastructure overview',
  },
  {
    id: 'security',
    label: 'Security',
    icon: 'shield',
    prompt: 'Run a security audit on my infrastructure',
  },
  {
    id: 'settings',
    label: 'Settings',
    icon: 'settings',
    prompt: 'Show me the application settings',
  },
];

/**
 * Quick action buttons shown in chat.
 * Pre-defined prompts for common operations.
 * One click sends the prompt.
 * Requirements: 16.5
 */
export function QuickActions({
  onSelect,
  className,
  compact = false,
}: QuickActionsProps) {
  const actions = compact ? DEFAULT_QUICK_ACTIONS : [...DEFAULT_QUICK_ACTIONS, ...EXTENDED_QUICK_ACTIONS];

  return (
    <div className={cn('space-y-2', className)}>
      {!compact && (
        <p className="text-xs text-[var(--text-tertiary)] mb-2">
          Quick actions
        </p>
      )}
      <div className={cn(
        'flex flex-wrap gap-2',
        compact && 'justify-center'
      )}>
        {actions.map((action) => (
          <QuickActionButton
            key={action.id}
            action={action}
            onClick={() => onSelect(action)}
            compact={compact}
          />
        ))}
      </div>
    </div>
  );
}

interface QuickActionButtonProps {
  action: QuickAction;
  onClick: () => void;
  compact?: boolean;
}

/**
 * Individual quick action button
 */
function QuickActionButton({ action, onClick, compact }: QuickActionButtonProps) {
  // Render the appropriate icon based on icon name
  const renderIcon = () => {
    const iconClass = cn(compact ? 'h-3 w-3' : 'h-4 w-4');
    switch (action.icon) {
      case 'rocket':
        return <Rocket className={iconClass} />;
      case 'arrow-up':
        return <ArrowUpCircle className={iconClass} />;
      case 'dollar':
        return <DollarSign className={iconClass} />;
      case 'rotate':
        return <RotateCcw className={iconClass} />;
      case 'activity':
        return <Activity className={iconClass} />;
      case 'server':
        return <Server className={iconClass} />;
      case 'shield':
        return <Shield className={iconClass} />;
      case 'settings':
        return <Settings className={iconClass} />;
      default:
        return <Rocket className={iconClass} />;
    }
  };

  return (
    <button
      onClick={onClick}
      className={cn(
        'inline-flex items-center gap-2 rounded-lg border border-[var(--border-default)]',
        'bg-[var(--background-secondary)] hover:bg-[var(--background-hover)]',
        'hover:border-[var(--border-hover)] transition-all duration-200',
        'text-[var(--text-secondary)] hover:text-[var(--text-primary)]',
        compact ? 'px-3 py-1.5 text-xs' : 'px-4 py-2 text-sm'
      )}
    >
      {renderIcon()}
      <span>{action.label}</span>
    </button>
  );
}

/**
 * Hook to get quick actions with custom additions
 */
export function useQuickActions(customActions?: QuickAction[]): QuickAction[] {
  return customActions
    ? [...DEFAULT_QUICK_ACTIONS, ...customActions]
    : DEFAULT_QUICK_ACTIONS;
}

export { DEFAULT_QUICK_ACTIONS, EXTENDED_QUICK_ACTIONS };
export default QuickActions;
