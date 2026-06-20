'use client';

import React from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { User, Link2, Palette, Cloud, Brain, DollarSign } from 'lucide-react';
import { cn } from '@/lib/utils';
import { PageContainer } from '@/components/layout/PageContainer';

interface SettingsLayoutProps {
  children: React.ReactNode;
}

const settingsNavItems = [
  {
    href: '/settings/profile',
    label: 'Profile',
    icon: User,
    description: 'Manage your personal information',
  },
  {
    href: '/settings/preferences',
    label: 'Preferences',
    icon: Brain,
    description: 'Configure AI recommendations',
  },
  {
    href: '/settings/budget',
    label: 'Budget',
    icon: DollarSign,
    description: 'Set monthly spending limits',
  },
  {
    href: '/settings/appearance',
    label: 'Appearance',
    icon: Palette,
    description: 'Customize theme and display',
  },
  {
    href: '/settings/integrations',
    label: 'Integrations',
    icon: Link2,
    description: 'Connect external services',
  },
  {
    href: '/settings/aws',
    label: 'AWS Tenant',
    icon: Cloud,
    description: 'Manage your AWS deployment account',
  },
];

/**
 * Settings layout with sidebar navigation
 * Provides consistent navigation across settings pages
 */
export default function SettingsLayout({ children }: SettingsLayoutProps) {
  const pathname = usePathname();

  return (
    <PageContainer maxWidth="xl">
      <div className="mb-8">
        <h1 className="text-2xl font-semibold text-[var(--text-primary)]">Settings</h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Manage your account settings and preferences
        </p>
      </div>

      <div className="flex flex-col gap-8 lg:flex-row">
        {/* Settings Navigation */}
        <nav className="w-full lg:w-64 shrink-0">
          <ul className="space-y-1">
            {settingsNavItems.map((item) => {
              const isActive = pathname === item.href;
              const Icon = item.icon;

              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    className={cn(
                      'flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors',
                      isActive
                        ? 'bg-[var(--background-tertiary)] text-[var(--text-primary)]'
                        : 'text-[var(--text-secondary)] hover:bg-[var(--background-hover)] hover:text-[var(--text-primary)]'
                    )}
                  >
                    <Icon className="h-4 w-4" />
                    <span>{item.label}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>

        {/* Settings Content */}
        <div className="flex-1 min-w-0">{children}</div>
      </div>
    </PageContainer>
  );
}
