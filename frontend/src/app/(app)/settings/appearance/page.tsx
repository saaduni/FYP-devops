'use client';

import React from 'react';
import { Moon, Sun } from 'lucide-react';
import { useTheme } from '@/contexts/ThemeContext';
import { cn } from '@/lib/utils';

/**
 * Appearance settings page
 * Allows users to toggle between dark and light themes
 */
export default function AppearancePage() {
  const { theme, setTheme } = useTheme();

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">Appearance</h2>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Customize how the app looks on your device
        </p>
      </div>

      <div className="rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] p-6">
        <h3 className="text-sm font-medium text-[var(--text-primary)] mb-4">Theme</h3>
        <p className="text-sm text-[var(--text-secondary)] mb-6">
          Select your preferred color scheme
        </p>

        <div className="flex gap-4">
          {/* Dark Theme Option */}
          <button
            onClick={() => setTheme('dark')}
            className={cn(
              'flex flex-col items-center gap-3 p-4 rounded-lg border-2 transition-all min-w-[140px]',
              theme === 'dark'
                ? 'border-[var(--accent-blue)] bg-[var(--background-tertiary)]'
                : 'border-[var(--border-default)] hover:border-[var(--border-hover)] hover:bg-[var(--background-hover)]'
            )}
          >
            <div className="w-16 h-12 rounded-md bg-[#000000] border border-[#262626] flex items-center justify-center">
              <Moon className="h-5 w-5 text-white" />
            </div>
            <span className="text-sm font-medium text-[var(--text-primary)]">Dark</span>
            {theme === 'dark' && (
              <span className="text-xs text-[var(--accent-blue)]">Active</span>
            )}
          </button>

          {/* Light Theme Option */}
          <button
            onClick={() => setTheme('light')}
            className={cn(
              'flex flex-col items-center gap-3 p-4 rounded-lg border-2 transition-all min-w-[140px]',
              theme === 'light'
                ? 'border-[var(--accent-blue)] bg-[var(--background-tertiary)]'
                : 'border-[var(--border-default)] hover:border-[var(--border-hover)] hover:bg-[var(--background-hover)]'
            )}
          >
            <div className="w-16 h-12 rounded-md bg-[#ffffff] border border-[#e5e5e5] flex items-center justify-center">
              <Sun className="h-5 w-5 text-black" />
            </div>
            <span className="text-sm font-medium text-[var(--text-primary)]">Light</span>
            {theme === 'light' && (
              <span className="text-xs text-[var(--accent-blue)]">Active</span>
            )}
          </button>
        </div>
      </div>

      <div className="rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] p-6">
        <h3 className="text-sm font-medium text-[var(--text-primary)] mb-2">Preview</h3>
        <p className="text-sm text-[var(--text-secondary)]">
          {theme === 'dark' 
            ? 'Dark theme: Black background with white text for reduced eye strain in low-light environments.'
            : 'Light theme: White background with black text for better visibility in bright environments.'}
        </p>
      </div>
    </div>
  );
}
