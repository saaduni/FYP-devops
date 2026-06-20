'use client';

import React, { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import {
  Search,
  Rocket,
  ArrowUpCircle,
  RotateCcw,
  Activity,
  Settings,
  FolderOpen,
  GitBranch,
  Server,
  X,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import type { Application } from '@/types';

interface ChatCommandPaletteProps {
  isOpen: boolean;
  onClose: () => void;
  onCommand: (command: string) => void;
  applications?: Application[];
  currentAppId?: string;
  currentEnvId?: string;
  onSwitchProject?: (appId: string) => void;
  onSwitchEnvironment?: (envId: string) => void;
}

interface CommandItem {
  id: string;
  label: string;
  description?: string;
  icon: React.ComponentType<{ className?: string }>;
  category: 'actions' | 'projects' | 'environments' | 'recent';
  action: () => void;
  keywords?: string[];
}

/**
 * Command palette for power users (Cmd+K in chat).
 * Quick access to projects, environments, and common commands.
 * Requirements: 16.7
 */
export function ChatCommandPalette({
  isOpen,
  onClose,
  onCommand,
  applications = [],
  currentAppId,
  currentEnvId,
  onSwitchProject,
  onSwitchEnvironment,
}: ChatCommandPaletteProps) {
  const [search, setSearch] = useState('');
  const [selectedIndex, setSelectedIndex] = useState(0);
  const prevSearchRef = useRef(search);
  const prevIsOpenRef = useRef(isOpen);

  // Build command list
  const commands = useMemo(() => {
    const items: CommandItem[] = [];

    // Action commands
    items.push(
      {
        id: 'deploy',
        label: 'Deploy to Production',
        description: 'Deploy the current application',
        icon: Rocket,
        category: 'actions',
        action: () => onCommand('Deploy my application to production'),
        keywords: ['deploy', 'release', 'ship'],
      },
      {
        id: 'scale',
        label: 'Scale Resources',
        description: 'Scale up or down',
        icon: ArrowUpCircle,
        category: 'actions',
        action: () => onCommand('Scale my resources'),
        keywords: ['scale', 'resize', 'capacity'],
      },
      {
        id: 'rollback',
        label: 'Rollback Deployment',
        description: 'Revert to previous version',
        icon: RotateCcw,
        category: 'actions',
        action: () => onCommand('Rollback to the previous deployment'),
        keywords: ['rollback', 'revert', 'undo'],
      },
      {
        id: 'status',
        label: 'Check Status',
        description: 'View deployment status',
        icon: Activity,
        category: 'actions',
        action: () => onCommand('Show me the current deployment status'),
        keywords: ['status', 'health', 'check'],
      },
      {
        id: 'infrastructure',
        label: 'View Infrastructure',
        description: 'See all resources',
        icon: Server,
        category: 'actions',
        action: () => onCommand('Show me the infrastructure overview'),
        keywords: ['infrastructure', 'resources', 'aws'],
      },
      {
        id: 'settings',
        label: 'Open Settings',
        description: 'Application settings',
        icon: Settings,
        category: 'actions',
        action: () => onCommand('Show me the application settings'),
        keywords: ['settings', 'config', 'configure'],
      }
    );

    // Project commands
    for (const app of applications) {
      items.push({
        id: `project-${app.appId}`,
        label: app.name,
        description: app.techStack,
        icon: FolderOpen,
        category: 'projects',
        action: () => onSwitchProject?.(app.appId),
        keywords: [app.name.toLowerCase(), app.techStack.toLowerCase()],
      });

      // Environment commands for current project
      if (app.appId === currentAppId) {
        for (const env of app.environments) {
          items.push({
            id: `env-${env.envId}`,
            label: `Switch to ${env.name}`,
            description: `${env.region} • ${env.status}`,
            icon: GitBranch,
            category: 'environments',
            action: () => onSwitchEnvironment?.(env.envId),
            keywords: [env.name.toLowerCase(), env.region.toLowerCase()],
          });
        }
      }
    }

    return items;
  }, [applications, currentAppId, onCommand, onSwitchProject, onSwitchEnvironment]);

  // Filter commands based on search
  const filteredCommands = useMemo(() => {
    if (!search) return commands;

    const searchLower = search.toLowerCase();
    return commands.filter((cmd) => {
      if (cmd.label.toLowerCase().includes(searchLower)) return true;
      if (cmd.description?.toLowerCase().includes(searchLower)) return true;
      if (cmd.keywords?.some((k) => k.includes(searchLower))) return true;
      return false;
    });
  }, [commands, search]);

  // Group commands by category
  const groupedCommands = useMemo(() => {
    const groups: Record<string, CommandItem[]> = {
      actions: [],
      projects: [],
      environments: [],
      recent: [],
    };

    for (const cmd of filteredCommands) {
      groups[cmd.category].push(cmd);
    }

    return groups;
  }, [filteredCommands]);

  // Handle search change - reset selection
  const handleSearchChange = useCallback((newSearch: string) => {
    setSearch(newSearch);
    if (newSearch !== prevSearchRef.current) {
      setSelectedIndex(0);
      prevSearchRef.current = newSearch;
    }
  }, []);

  // Reset state when closing
  useEffect(() => {
    if (!isOpen && prevIsOpenRef.current) {
      // Delay reset to avoid setState during render
      const timer = setTimeout(() => {
        setSearch('');
        setSelectedIndex(0);
        prevSearchRef.current = '';
      }, 0);
      return () => clearTimeout(timer);
    }
    prevIsOpenRef.current = isOpen;
  }, [isOpen]);

  // Keyboard navigation
  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent) => {
      switch (e.key) {
        case 'ArrowDown':
          e.preventDefault();
          setSelectedIndex((prev) =>
            Math.min(prev + 1, filteredCommands.length - 1)
          );
          break;
        case 'ArrowUp':
          e.preventDefault();
          setSelectedIndex((prev) => Math.max(prev - 1, 0));
          break;
        case 'Enter':
          e.preventDefault();
          if (filteredCommands[selectedIndex]) {
            filteredCommands[selectedIndex].action();
            onClose();
          }
          break;
        case 'Escape':
          e.preventDefault();
          onClose();
          break;
      }
    },
    [filteredCommands, selectedIndex, onClose]
  );

  // Global keyboard shortcut
  useEffect(() => {
    const handleGlobalKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault();
        if (isOpen) {
          onClose();
        }
      }
    };

    document.addEventListener('keydown', handleGlobalKeyDown);
    return () => document.removeEventListener('keydown', handleGlobalKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center pt-[20vh]">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/50 backdrop-blur-sm"
        onClick={onClose}
      />

      {/* Palette */}
      <div
        className="relative w-full max-w-lg mx-4 rounded-xl border border-[var(--border-default)] bg-[var(--background-secondary)] shadow-2xl overflow-hidden"
        onKeyDown={handleKeyDown}
      >
        {/* Search input */}
        <div className="flex items-center gap-3 px-4 py-3 border-b border-[var(--border-default)]">
          <Search className="h-4 w-4 text-[var(--text-tertiary)]" />
          <input
            type="text"
            value={search}
            onChange={(e) => handleSearchChange(e.target.value)}
            placeholder="Type a command or search..."
            className="flex-1 bg-transparent text-sm text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)] focus:outline-none"
            autoFocus
          />
          <button
            onClick={onClose}
            className="p-1 rounded hover:bg-[var(--background-hover)]"
          >
            <X className="h-4 w-4 text-[var(--text-tertiary)]" />
          </button>
        </div>

        {/* Commands list */}
        <div className="max-h-80 overflow-y-auto py-2">
          {filteredCommands.length === 0 ? (
            <div className="px-4 py-8 text-center text-sm text-[var(--text-tertiary)]">
              No commands found
            </div>
          ) : (
            <>
              <CommandGroup
                title="Actions"
                commands={groupedCommands.actions}
                selectedIndex={selectedIndex}
                startIndex={0}
                onSelect={(cmd) => {
                  cmd.action();
                  onClose();
                }}
              />
              <CommandGroup
                title="Projects"
                commands={groupedCommands.projects}
                selectedIndex={selectedIndex}
                startIndex={groupedCommands.actions.length}
                onSelect={(cmd) => {
                  cmd.action();
                  onClose();
                }}
              />
              <CommandGroup
                title="Environments"
                commands={groupedCommands.environments}
                selectedIndex={selectedIndex}
                startIndex={
                  groupedCommands.actions.length + groupedCommands.projects.length
                }
                onSelect={(cmd) => {
                  cmd.action();
                  onClose();
                }}
              />
            </>
          )}
        </div>

        {/* Footer */}
        <div className="px-4 py-2 border-t border-[var(--border-default)] bg-[var(--background-tertiary)]">
          <div className="flex items-center justify-between text-xs text-[var(--text-tertiary)]">
            <div className="flex items-center gap-4">
              <span className="flex items-center gap-1">
                <kbd className="px-1.5 py-0.5 rounded bg-[var(--background-primary)] border border-[var(--border-default)]">
                  ↑↓
                </kbd>
                Navigate
              </span>
              <span className="flex items-center gap-1">
                <kbd className="px-1.5 py-0.5 rounded bg-[var(--background-primary)] border border-[var(--border-default)]">
                  ↵
                </kbd>
                Select
              </span>
              <span className="flex items-center gap-1">
                <kbd className="px-1.5 py-0.5 rounded bg-[var(--background-primary)] border border-[var(--border-default)]">
                  esc
                </kbd>
                Close
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}


interface CommandGroupProps {
  title: string;
  commands: CommandItem[];
  selectedIndex: number;
  startIndex: number;
  onSelect: (cmd: CommandItem) => void;
}

/**
 * Command group with title
 */
function CommandGroup({
  title,
  commands,
  selectedIndex,
  startIndex,
  onSelect,
}: CommandGroupProps) {
  if (commands.length === 0) return null;

  return (
    <div className="px-2">
      <div className="px-2 py-1.5 text-xs font-medium text-[var(--text-tertiary)] uppercase tracking-wider">
        {title}
      </div>
      {commands.map((cmd, index) => {
        const globalIndex = startIndex + index;
        const isSelected = globalIndex === selectedIndex;

        return (
          <button
            key={cmd.id}
            onClick={() => onSelect(cmd)}
            className={cn(
              'w-full flex items-center gap-3 px-2 py-2 rounded-lg text-left transition-colors',
              isSelected
                ? 'bg-[var(--background-active)] text-[var(--text-primary)]'
                : 'text-[var(--text-secondary)] hover:bg-[var(--background-hover)]'
            )}
          >
            <cmd.icon
              className={cn(
                'h-4 w-4 flex-shrink-0',
                isSelected ? 'text-[var(--accent-blue)]' : 'text-[var(--text-tertiary)]'
              )}
            />
            <div className="flex-1 min-w-0">
              <div className="text-sm truncate">{cmd.label}</div>
              {cmd.description && (
                <div className="text-xs text-[var(--text-tertiary)] truncate">
                  {cmd.description}
                </div>
              )}
            </div>
          </button>
        );
      })}
    </div>
  );
}

/**
 * Hook to manage command palette state
 */
export function useCommandPalette() {
  const [isOpen, setIsOpen] = useState(false);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault();
        setIsOpen((prev) => !prev);
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, []);

  return {
    isOpen,
    open: () => setIsOpen(true),
    close: () => setIsOpen(false),
    toggle: () => setIsOpen((prev) => !prev),
  };
}

export default ChatCommandPalette;
