'use client';

import * as React from 'react';
import { useRouter } from 'next/navigation';

interface RouteAutoRefreshProps {
  intervalMs?: number;
  enabled?: boolean;
}

export function RouteAutoRefresh({
  intervalMs = 5000,
  enabled = true,
}: RouteAutoRefreshProps) {
  const router = useRouter();

  React.useEffect(() => {
    if (!enabled) return;

    const refresh = () => {
      if (document.visibilityState === 'visible') {
        router.refresh();
      }
    };

    refresh();
    const interval = window.setInterval(refresh, intervalMs);
    return () => window.clearInterval(interval);
  }, [enabled, intervalMs, router]);

  return null;
}

RouteAutoRefresh.displayName = 'RouteAutoRefresh';
