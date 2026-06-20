'use client';

import { useEffect, useCallback, useRef } from 'react';

/**
 * Keyboard shortcut definition
 */
export interface KeyboardShortcut {
  /** Unique identifier for the shortcut */
  id: string;
  /** Key to trigger the shortcut (e.g., 'k', 'Enter', 'Escape') */
  key: string;
  /** Require Ctrl/Cmd key */
  ctrlOrCmd?: boolean;
  /** Require Shift key */
  shift?: boolean;
  /** Require Alt key */
  alt?: boolean;
  /** Callback when shortcut is triggered */
  callback: (event: KeyboardEvent) => void;
  /** Description for accessibility */
  description: string;
  /** Whether the shortcut is enabled */
  enabled?: boolean;
  /** Prevent default browser behavior */
  preventDefault?: boolean;
}

/**
 * Global keyboard shortcuts registry
 */
const globalShortcuts = new Map<string, KeyboardShortcut>();

/**
 * Hook for managing keyboard shortcuts
 * Provides keyboard navigation support for common actions
 * Requirements: 13.3
 */
export function useKeyboardShortcuts(shortcuts: KeyboardShortcut[]) {
  const shortcutsRef = useRef(shortcuts);
  shortcutsRef.current = shortcuts;

  const handleKeyDown = useCallback((event: KeyboardEvent) => {
    // Don't trigger shortcuts when typing in inputs
    const target = event.target as HTMLElement;
    const isInputElement = 
      target.tagName === 'INPUT' ||
      target.tagName === 'TEXTAREA' ||
      target.isContentEditable;

    for (const shortcut of shortcutsRef.current) {
      if (shortcut.enabled === false) continue;

      if (!event.key || !shortcut.key) continue;

      const keyMatches = event.key.toLowerCase() === shortcut.key.toLowerCase();
      const ctrlOrCmdMatches = shortcut.ctrlOrCmd 
        ? (event.metaKey || event.ctrlKey) 
        : !(event.metaKey || event.ctrlKey);
      const shiftMatches = shortcut.shift ? event.shiftKey : !event.shiftKey;
      const altMatches = shortcut.alt ? event.altKey : !event.altKey;

      if (keyMatches && ctrlOrCmdMatches && shiftMatches && altMatches) {
        // Allow shortcuts with modifiers even in input fields
        if (isInputElement && !shortcut.ctrlOrCmd && !shortcut.alt) {
          continue;
        }

        if (shortcut.preventDefault !== false) {
          event.preventDefault();
        }
        shortcut.callback(event);
        return;
      }
    }
  }, []);

  useEffect(() => {
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [handleKeyDown]);

  return {
    shortcuts: shortcutsRef.current,
  };
}

/**
 * Hook for registering global keyboard shortcuts
 * These persist across component unmounts
 */
export function useGlobalShortcut(shortcut: KeyboardShortcut) {
  useEffect(() => {
    globalShortcuts.set(shortcut.id, shortcut);
    return () => {
      globalShortcuts.delete(shortcut.id);
    };
  }, [shortcut]);
}

/**
 * Get all registered global shortcuts
 */
export function getGlobalShortcuts(): KeyboardShortcut[] {
  return Array.from(globalShortcuts.values());
}

/**
 * Common keyboard shortcuts for the application
 */
export const COMMON_SHORTCUTS = {
  COMMAND_PALETTE: {
    id: 'command-palette',
    key: 'k',
    ctrlOrCmd: true,
    description: 'Open command palette',
  },
  SEARCH: {
    id: 'search',
    key: '/',
    description: 'Focus search',
  },
  ESCAPE: {
    id: 'escape',
    key: 'Escape',
    description: 'Close modal or cancel',
  },
  NAVIGATE_DASHBOARD: {
    id: 'nav-dashboard',
    key: 'd',
    ctrlOrCmd: true,
    shift: true,
    description: 'Go to Dashboard',
  },
  NAVIGATE_APPLICATIONS: {
    id: 'nav-applications',
    key: 'a',
    ctrlOrCmd: true,
    shift: true,
    description: 'Go to Applications',
  },
  NAVIGATE_DEPLOYMENTS: {
    id: 'nav-deployments',
    key: 'e',
    ctrlOrCmd: true,
    shift: true,
    description: 'Go to Deployments',
  },
  NAVIGATE_CHAT: {
    id: 'nav-chat',
    key: 'c',
    ctrlOrCmd: true,
    shift: true,
    description: 'Go to Chat',
  },
  NEW_CHAT: {
    id: 'new-chat',
    key: 'n',
    ctrlOrCmd: true,
    description: 'Start new chat',
  },
} as const;

export default useKeyboardShortcuts;
