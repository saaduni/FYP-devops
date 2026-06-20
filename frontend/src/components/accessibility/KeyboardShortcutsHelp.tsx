'use client';

import React, { useState, useEffect } from 'react';
import { X, Keyboard } from 'lucide-react';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { useFocusTrap } from '@/hooks/useFocusManagement';

interface ShortcutItem {
  keys: string[];
  description: string;
}

interface ShortcutGroup {
  title: string;
  shortcuts: ShortcutItem[];
}

const SHORTCUT_GROUPS: ShortcutGroup[] = [
  {
    title: 'Navigation',
    shortcuts: [
      { keys: ['Ctrl/⌘', 'Shift', 'D'], description: 'Go to Dashboard' },
      { keys: ['Ctrl/⌘', 'Shift', 'A'], description: 'Go to Applications' },
      { keys: ['Ctrl/⌘', 'Shift', 'E'], description: 'Go to Deployments' },
      { keys: ['Ctrl/⌘', 'Shift', 'C'], description: 'Go to Chat' },
    ],
  },
  {
    title: 'Actions',
    shortcuts: [
      { keys: ['Ctrl/⌘', 'K'], description: 'Open command palette' },
      { keys: ['Ctrl/⌘', 'N'], description: 'Start new chat' },
      { keys: ['/'], description: 'Focus search' },
      { keys: ['Esc'], description: 'Close modal or cancel' },
    ],
  },
  {
    title: 'Chat',
    shortcuts: [
      { keys: ['Enter'], description: 'Send message' },
      { keys: ['Shift', 'Enter'], description: 'New line in message' },
      { keys: ['↑'], description: 'Edit last message' },
    ],
  },
  {
    title: 'General',
    shortcuts: [
      { keys: ['Tab'], description: 'Move to next element' },
      { keys: ['Shift', 'Tab'], description: 'Move to previous element' },
      { keys: ['Space'], description: 'Activate button/checkbox' },
      { keys: ['?'], description: 'Show keyboard shortcuts' },
    ],
  },
];

interface KeyboardShortcutsHelpProps {
  isOpen: boolean;
  onClose: () => void;
}

/**
 * Keyboard shortcuts help dialog
 * Shows all available keyboard shortcuts
 * Requirements: 13.3
 */
export function KeyboardShortcutsHelp({ isOpen, onClose }: KeyboardShortcutsHelpProps) {
  const containerRef = useFocusTrap(isOpen);

  // Close on Escape
  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && isOpen) {
        onClose();
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center"
      role="dialog"
      aria-modal="true"
      aria-labelledby="keyboard-shortcuts-title"
    >
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/50 backdrop-blur-sm"
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Dialog */}
      <div
        ref={containerRef}
        className="relative w-full max-w-2xl max-h-[80vh] mx-4 rounded-xl border border-[var(--border-default)] bg-[var(--background-secondary)] shadow-2xl overflow-hidden"
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-[var(--border-default)]">
          <div className="flex items-center gap-3">
            <Keyboard className="h-5 w-5 text-[var(--accent-blue)]" aria-hidden="true" />
            <h2
              id="keyboard-shortcuts-title"
              className="text-lg font-semibold text-[var(--text-primary)]"
            >
              Keyboard Shortcuts
            </h2>
          </div>
          <Button
            variant="ghost"
            size="icon"
            onClick={onClose}
            aria-label="Close keyboard shortcuts help"
          >
            <X className="h-4 w-4" />
          </Button>
        </div>

        {/* Content */}
        <div className="p-6 overflow-y-auto max-h-[calc(80vh-80px)]">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {SHORTCUT_GROUPS.map((group) => (
              <div key={group.title}>
                <h3 className="text-sm font-semibold text-[var(--text-primary)] mb-3">
                  {group.title}
                </h3>
                <ul className="space-y-2" role="list">
                  {group.shortcuts.map((shortcut, index) => (
                    <li
                      key={index}
                      className="flex items-center justify-between text-sm"
                    >
                      <span className="text-[var(--text-secondary)]">
                        {shortcut.description}
                      </span>
                      <div className="flex items-center gap-1">
                        {shortcut.keys.map((key, keyIndex) => (
                          <React.Fragment key={keyIndex}>
                            <kbd
                              className={cn(
                                'px-2 py-1 rounded',
                                'bg-[var(--background-tertiary)] border border-[var(--border-default)]',
                                'text-xs font-mono text-[var(--text-primary)]'
                              )}
                            >
                              {key}
                            </kbd>
                            {keyIndex < shortcut.keys.length - 1 && (
                              <span className="text-[var(--text-tertiary)]">+</span>
                            )}
                          </React.Fragment>
                        ))}
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>

        {/* Footer */}
        <div className="px-6 py-3 border-t border-[var(--border-default)] bg-[var(--background-tertiary)]">
          <p className="text-xs text-[var(--text-tertiary)] text-center">
            Press <kbd className="px-1.5 py-0.5 rounded bg-[var(--background-primary)] border border-[var(--border-default)] text-[var(--text-secondary)]">?</kbd> anywhere to show this help
          </p>
        </div>
      </div>
    </div>
  );
}

/**
 * Hook to manage keyboard shortcuts help dialog
 */
export function useKeyboardShortcutsHelp() {
  const [isOpen, setIsOpen] = useState(false);

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      // Don't trigger when typing in inputs
      const target = event.target as HTMLElement;
      if (
        target.tagName === 'INPUT' ||
        target.tagName === 'TEXTAREA' ||
        target.isContentEditable
      ) {
        return;
      }

      if (event.key === '?' && !event.ctrlKey && !event.metaKey && !event.altKey) {
        event.preventDefault();
        setIsOpen(true);
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, []);

  return {
    isOpen,
    open: () => setIsOpen(true),
    close: () => setIsOpen(false),
  };
}

export default KeyboardShortcutsHelp;
