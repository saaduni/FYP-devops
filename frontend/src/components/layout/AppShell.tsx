'use client';

import React, { useState, useCallback } from 'react';
import { useRouter, usePathname } from 'next/navigation';
import { cn } from '@/lib/utils';
import { Sidebar } from './Sidebar';
import { Header } from './Header';
import { SkipLink } from '@/components/accessibility/SkipLink';
import { KeyboardShortcutsHelp, useKeyboardShortcutsHelp } from '@/components/accessibility/KeyboardShortcutsHelp';
import { AnnouncementProvider } from '@/components/accessibility/LiveRegion';
import { useKeyboardShortcuts, COMMON_SHORTCUTS } from '@/hooks/useKeyboardShortcuts';

export interface BreadcrumbItem {
  label: string;
  href?: string;
}

interface AppShellProps {
  children: React.ReactNode;
  breadcrumbs?: BreadcrumbItem[];
  title?: string;
  actions?: React.ReactNode;
}

/**
 * Main application shell with sidebar and header.
 * Dark theme with Vercel-inspired styling.
 * Includes accessibility features: skip links, keyboard shortcuts, screen reader support
 * Requirements: 13.1, 13.3, 15.6
 */
export function AppShell({ children, breadcrumbs, title, actions }: AppShellProps) {
  const router = useRouter();
  const pathname = usePathname();
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const keyboardShortcutsHelp = useKeyboardShortcutsHelp();

  // Routes that own their own top bar / full-bleed layout. We hide the global
  // header on these so we don't waste a 64px black strip above the page.
  const hideHeader = /\/applications\/[^/]+\/deploy(\/|$|\?)/.test(pathname || '');

  const toggleSidebar = useCallback(() => {
    setSidebarCollapsed(prev => !prev);
  }, []);

  const toggleMobileMenu = useCallback(() => {
    setMobileMenuOpen(prev => !prev);
  }, []);

  const closeMobileMenu = useCallback(() => {
    setMobileMenuOpen(false);
  }, []);

  // Register keyboard shortcuts for navigation
  useKeyboardShortcuts([
    {
      ...COMMON_SHORTCUTS.NAVIGATE_DASHBOARD,
      callback: () => router.push('/dashboard'),
    },
    {
      ...COMMON_SHORTCUTS.NAVIGATE_APPLICATIONS,
      callback: () => router.push('/applications'),
    },
    {
      ...COMMON_SHORTCUTS.NAVIGATE_DEPLOYMENTS,
      callback: () => router.push('/deployments'),
    },
    {
      ...COMMON_SHORTCUTS.NAVIGATE_CHAT,
      callback: () => router.push('/chat'),
    },
    {
      ...COMMON_SHORTCUTS.NEW_CHAT,
      callback: () => router.push('/chat'),
    },
  ]);

  return (
    <AnnouncementProvider>
      <div className="flex h-screen overflow-hidden bg-background">
        {/* Skip link for keyboard navigation - Requirements: 13.3 */}
        <SkipLink targetId="main-content" />

        {/* Sidebar */}
        <Sidebar
          collapsed={sidebarCollapsed}
          onToggle={toggleSidebar}
          mobileOpen={mobileMenuOpen}
          onMobileClose={closeMobileMenu}
        />

        {/* Mobile overlay */}
        {mobileMenuOpen && (
          <div
            className="fixed inset-0 z-40 bg-black/50 lg:hidden"
            onClick={closeMobileMenu}
            aria-hidden="true"
          />
        )}

        {/* Main content area */}
        <div
          className={cn(
            "flex flex-1 flex-col overflow-hidden transition-all duration-300",
            sidebarCollapsed ? "lg:ml-16" : "lg:ml-[var(--sidebar-width)]"
          )}
        >
          {/* Header — hidden on full-bleed routes (e.g. the deploy workspace)
              so those pages own their own top bar. */}
          {!hideHeader && (
            <Header
              title={title}
              breadcrumbs={breadcrumbs}
              actions={actions}
              onMenuClick={toggleMobileMenu}
              sidebarCollapsed={sidebarCollapsed}
            />
          )}

          {/* Page content - Requirements: 13.3 */}
          <main
            id="main-content"
            className="flex-1 overflow-auto"
            tabIndex={-1}
            role="main"
            aria-label="Main content"
          >
            <div className="h-full">
              {children}
            </div>
          </main>
        </div>

        {/* Keyboard shortcuts help dialog - Requirements: 13.3 */}
        <KeyboardShortcutsHelp
          isOpen={keyboardShortcutsHelp.isOpen}
          onClose={keyboardShortcutsHelp.close}
        />
      </div>
    </AnnouncementProvider>
  );
}
