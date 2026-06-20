'use client';

import React from 'react';
import { AppShell } from '@/components/layout/AppShell';
import { QueryProvider } from '@/lib/query-client';

/**
 * App Layout Component
 * Wraps authenticated pages with AppShell (sidebar + header)
 * Requirements: 13.1, 15.6
 */
export default function AppLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <QueryProvider>
      <AppShell>
        {children}
      </AppShell>
    </QueryProvider>
  );
}
