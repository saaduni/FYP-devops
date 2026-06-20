'use client';

import React from 'react';
import Link from 'next/link';
import { Menu, ChevronRight } from 'lucide-react';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';

export interface BreadcrumbItem {
  label: string;
  href?: string;
}

interface HeaderProps {
  title?: string;
  breadcrumbs?: BreadcrumbItem[];
  actions?: React.ReactNode;
  onMenuClick?: () => void;
  sidebarCollapsed?: boolean;
}

/**
 * Page header with breadcrumbs and actions.
 * Minimal design with subtle bottom border.
 * Requirements: 13.1, 15.6
 */
export function Header({
  title,
  breadcrumbs,
  actions,
  onMenuClick,
}: HeaderProps) {
  return (
    <header className="sticky top-0 z-30 flex h-[var(--header-height)] items-center justify-between border-b border-border bg-background px-4 lg:px-6">
      <div className="flex items-center gap-4">
        {/* Mobile menu button */}
        <Button
          variant="ghost"
          size="icon"
          className="lg:hidden"
          onClick={onMenuClick}
          aria-label="Toggle menu"
        >
          <Menu className="h-5 w-5" />
        </Button>

        {/* Breadcrumbs */}
        {breadcrumbs && breadcrumbs.length > 0 && (
          <nav aria-label="Breadcrumb" className="hidden sm:block">
            <ol className="flex items-center gap-1 text-sm">
              {breadcrumbs.map((item, index) => (
                <li key={index} className="flex items-center gap-1">
                  {index > 0 && (
                    <ChevronRight className="h-4 w-4 text-foreground-tertiary" />
                  )}
                  {item.href ? (
                    <Link
                      href={item.href}
                      className={cn(
                        "text-foreground-secondary hover:text-foreground transition-colors",
                        index === breadcrumbs.length - 1 && "text-foreground font-medium"
                      )}
                    >
                      {item.label}
                    </Link>
                  ) : (
                    <span
                      className={cn(
                        "text-foreground-secondary",
                        index === breadcrumbs.length - 1 && "text-foreground font-medium"
                      )}
                    >
                      {item.label}
                    </span>
                  )}
                </li>
              ))}
            </ol>
          </nav>
        )}

        {/* Title (shown when no breadcrumbs) */}
        {title && (!breadcrumbs || breadcrumbs.length === 0) && (
          <h1 className="text-lg font-semibold text-foreground">{title}</h1>
        )}
      </div>

      {/* Actions */}
      {actions && (
        <div className="flex items-center gap-2">
          {actions}
        </div>
      )}
    </header>
  );
}
