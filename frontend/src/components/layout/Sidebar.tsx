'use client';

import React from 'react';
import Link from 'next/link';
import Image from 'next/image';
import { usePathname } from 'next/navigation';
import {
  Home,
  Boxes,
  Sparkles,
  Gauge,
  Settings,
  Users,
  Wallet,
  Building2,
  ChevronsLeft,
  ChevronsRight,
  LogOut,
  X,
  Moon,
  Sun,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { useAuth } from '@/contexts/AuthContext';
import { useTheme } from '@/contexts/ThemeContext';
import { useRBAC } from '@/hooks/useRBAC';
import { Button } from '@/components/ui/button';
import type { UserRole } from '@/types/user';

interface SidebarProps {
  collapsed?: boolean;
  onToggle?: () => void;
  mobileOpen?: boolean;
  onMobileClose?: () => void;
}

interface NavItem {
  label: string;
  href: string;
  icon: React.ReactNode;
  /** Roles that can see this item. If undefined, visible to all authenticated users */
  roles?: UserRole[];
  /** If true, only viewers are excluded (for deployment actions) */
  excludeViewers?: boolean;
}

const mainNavItems: NavItem[] = [
  { label: 'Dashboard',    href: '/dashboard',   icon: <Home className="h-[18px] w-[18px]" strokeWidth={1.75} /> },
  { label: 'Applications', href: '/applications', icon: <Boxes className="h-[18px] w-[18px]" strokeWidth={1.75} /> },
  { label: 'AI Chat',      href: '/chat',        icon: <Sparkles className="h-[18px] w-[18px]" strokeWidth={1.75} /> },
  { label: 'Monitoring',   href: '/monitoring',  icon: <Gauge className="h-[18px] w-[18px]" strokeWidth={1.75} /> },
  { label: 'Billing',      href: '/billing',     icon: <Wallet className="h-[18px] w-[18px]" strokeWidth={1.75} /> },
];

const adminNavItems: NavItem[] = [
  { label: 'Admin',   href: '/admin',         icon: <Home className="h-[18px] w-[18px]" strokeWidth={1.75} />,     roles: ['admin'] },
  { label: 'Tenants', href: '/admin/tenants', icon: <Building2 className="h-[18px] w-[18px]" strokeWidth={1.75} />, roles: ['admin'] },
];

const bottomNavItems: NavItem[] = [
  { label: 'Settings', href: '/settings', icon: <Settings className="h-[18px] w-[18px]" strokeWidth={1.75} /> },
];

/**
 * Navigation sidebar with dark background.
 * Features:
 * - Logo at top
 * - Navigation items with icons
 * - Active state indicator (left border accent)
 * - Collapsible on desktop, slide-out on mobile
 * - User menu at bottom
 * - Hide items based on user role
 * Requirements: 10.2, 10.3, 10.5, 15.6
 */
export function Sidebar({
  collapsed = false,
  onToggle,
  mobileOpen = false,
  onMobileClose,
}: SidebarProps) {
  const pathname = usePathname();
  const { user, logout, isAuthenticated } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const { isAdmin, isViewer, canAccessAdmin } = useRBAC();

  const userRole = user?.role;

  /**
   * Check if a nav item should be visible based on user role
   * Requirements: 10.2, 10.3, 10.5
   */
  const isItemVisible = (item: NavItem) => {
    // If item has specific roles defined, check if user has one of them
    if (item.roles) {
      if (!userRole) return false;
      return item.roles.includes(userRole);
    }
    // If item excludes viewers, hide for viewer role
    if (item.excludeViewers && isViewer) {
      return false;
    }
    // Otherwise visible to all authenticated users
    return true;
  };

  const isActive = (href: string) => {
    if (href === '/dashboard') {
      return pathname === '/dashboard' || pathname === '/';
    }
    if (href === '/admin') {
      return pathname === '/admin';
    }
    return pathname.startsWith(href);
  };

  const handleLogout = async () => {
    await logout();
  };

  const NavLink = ({ item }: { item: NavItem }) => {
    if (!isItemVisible(item)) return null;

    const active = isActive(item.href);

    return (
      <Link
        href={item.href}
        onClick={onMobileClose}
        title={collapsed ? item.label : undefined}
        className={cn(
          "relative flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] transition-all",
          collapsed && "justify-center px-0",
          active
            ? "bg-[var(--accent-purple)]/10 text-[var(--accent-purple)] font-medium"
            : "text-[var(--text-secondary)] font-normal hover:bg-[var(--background-hover)] hover:text-[var(--text-primary)]"
        )}
        aria-current={active ? 'page' : undefined}
      >
        {active && !collapsed && (
          <span className="absolute left-0 top-1/2 -translate-y-1/2 h-5 w-0.5 rounded-r bg-[var(--accent-purple)]" />
        )}
        <span className="flex-shrink-0">{item.icon}</span>
        {!collapsed && <span className="truncate">{item.label}</span>}
      </Link>
    );
  };

  const sidebarContent = (
    <>
      {/* Logo */}
      <div className={cn(
        "flex h-[var(--header-height)] items-center border-b border-[var(--border-default)]",
        collapsed ? "justify-center px-2" : "justify-between px-4"
      )}>
        <Link href="/dashboard" className="flex items-center gap-2 min-w-0" onClick={onMobileClose}>
          <Image
            src="/logo.png"
            alt="InfroAI Logo"
            width={28}
            height={28}
            className="h-7 w-7 rounded-md"
          />
          {!collapsed && (
            <span className="text-[15px] font-semibold text-[var(--text-primary)] tracking-tight">InfroAI</span>
          )}
        </Link>

        {!collapsed && (
          <>
            <Button variant="ghost" size="icon" className="lg:hidden h-8 w-8" onClick={onMobileClose} aria-label="Close menu">
              <X className="h-4 w-4" />
            </Button>
            <Button variant="ghost" size="icon" className="hidden lg:flex h-8 w-8 text-[var(--text-tertiary)]" onClick={onToggle} aria-label="Collapse sidebar">
              <ChevronsLeft className="h-4 w-4" />
            </Button>
          </>
        )}
      </div>

      {collapsed && (
        <div className="hidden lg:flex justify-center pt-2">
          <Button variant="ghost" size="icon" className="h-7 w-7 text-[var(--text-tertiary)]" onClick={onToggle} aria-label="Expand sidebar">
            <ChevronsRight className="h-4 w-4" />
          </Button>
        </div>
      )}

      {/* Main navigation */}
      <nav className={cn("flex-1 overflow-y-auto", collapsed ? "px-2 py-3" : "px-3 py-4")} aria-label="Main navigation">
        {!collapsed && (
          <p className="px-2 mb-2 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-tertiary)]">
            Workspace
          </p>
        )}
        <div className="space-y-0.5">
          {mainNavItems.map((item) => (
            <NavLink key={item.href} item={item} />
          ))}
        </div>

        {/* Admin section - only visible to admins */}
        {canAccessAdmin && (
          <div className="mt-5 pt-4 border-t border-[var(--border-default)]">
            {!collapsed && (
              <p className="px-2 mb-2 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-tertiary)]">
                Admin
              </p>
            )}
            <div className="space-y-0.5">
              {adminNavItems.map((item) => (
                <NavLink key={item.href} item={item} />
              ))}
            </div>
          </div>
        )}
      </nav>

      {/* Bottom section */}
      <div className={cn(
        "border-t border-[var(--border-default)] space-y-0.5",
        collapsed ? "px-2 py-2" : "px-3 py-3"
      )}>
        <button
          type="button"
          onClick={toggleTheme}
          title={collapsed ? (theme === 'dark' ? 'Light mode' : 'Dark mode') : undefined}
          className={cn(
            "flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] w-full text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--background-hover)] transition-colors",
            collapsed && "justify-center px-0"
          )}
          aria-label="Toggle theme"
        >
          {theme === 'dark'
            ? <Sun className="h-[18px] w-[18px]" strokeWidth={1.75} />
            : <Moon className="h-[18px] w-[18px]" strokeWidth={1.75} />}
          {!collapsed && <span>{theme === 'dark' ? 'Light mode' : 'Dark mode'}</span>}
        </button>

        {bottomNavItems.map((item) => (
          <NavLink key={item.href} item={item} />
        ))}

        {/* User info and logout */}
        {isAuthenticated && user && (
          <div className="mt-2 pt-3 border-t border-[var(--border-default)]">
            <div className={cn(
              "flex items-center gap-2.5 rounded-lg",
              collapsed ? "justify-center py-1" : "px-2 py-1.5"
            )}>
              <div className="flex h-7 w-7 items-center justify-center rounded-full bg-gradient-to-br from-[var(--accent-purple)] to-[var(--accent-blue)] text-[11px] font-semibold text-white flex-shrink-0">
                {user.username?.charAt(0).toUpperCase() || 'U'}
              </div>
              {!collapsed && (
                <div className="flex-1 min-w-0">
                  <p className="text-[13px] font-medium text-[var(--text-primary)] truncate leading-tight">
                    {user.fullName || user.username}
                  </p>
                  <p className="text-[11px] text-[var(--text-tertiary)] truncate">
                    {user.email}
                  </p>
                </div>
              )}
            </div>
            <button
              type="button"
              onClick={handleLogout}
              title={collapsed ? 'Sign out' : undefined}
              className={cn(
                "mt-1 flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] w-full text-[var(--text-secondary)] hover:text-[var(--status-error)] hover:bg-[var(--status-error-bg)] transition-colors",
                collapsed && "justify-center px-0"
              )}
            >
              <LogOut className="h-[16px] w-[16px]" strokeWidth={1.75} />
              {!collapsed && <span>Sign out</span>}
            </button>
          </div>
        )}
      </div>
    </>
  );

  return (
    <>
      {/* Desktop sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-50 hidden lg:flex flex-col border-r border-[var(--border-default)] bg-[var(--background-secondary)] transition-all duration-300",
          collapsed ? "w-16" : "w-[var(--sidebar-width)]"
        )}
      >
        {sidebarContent}
      </aside>

      {/* Mobile sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-50 flex lg:hidden flex-col w-[var(--sidebar-width)] border-r border-[var(--border-default)] bg-[var(--background-secondary)] transition-transform duration-300",
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        )}
      >
        {sidebarContent}
      </aside>
    </>
  );
}
