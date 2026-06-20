'use client';

import * as React from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useApplicationEvents, type ApplicationEventMessage } from '@/hooks';
import {
  CheckCircle,
  ExternalLink,
  Loader2,
  Rocket,
  Save,
  X,
  XCircle,
} from 'lucide-react';

interface ApplicationRealtimeBridgeProps {
  appId: string;
}

/**
 * Keeps the server-rendered application detail shell fresh while app-scoped
 * websocket events stream in. Refresh is intentionally throttled so progress
 * events do not trigger excessive rerenders.
 */
export function ApplicationRealtimeBridge({ appId }: ApplicationRealtimeBridgeProps) {
  const router = useRouter();
  const lastRefreshRef = React.useRef(0);
  const [notification, setNotification] = React.useState<ApplicationEventMessage | null>(null);

  const refreshPage = React.useCallback(() => {
    const now = Date.now();
    if (now - lastRefreshRef.current < 1500) {
      return;
    }
    lastRefreshRef.current = now;
    router.refresh();
  }, [router]);

  const handleEvent = React.useCallback((event: ApplicationEventMessage) => {
    if (!event?.type) return;
    if (
      event.type === 'app_deployment_started' ||
      event.type === 'app_deployment_completed' ||
      event.type === 'app_status_update' ||
      event.type === 'app_env_vars_updated'
    ) {
      setNotification(event);
      refreshPage();
    }
  }, [refreshPage]);

  useApplicationEvents({
    appId,
    onEvent: handleEvent,
  });

  React.useEffect(() => {
    if (!notification) return;
    if (
      notification.type === 'app_deployment_completed' ||
      notification.type === 'app_env_vars_updated'
    ) {
      const timeout = setTimeout(() => setNotification(null), 8000);
      return () => clearTimeout(timeout);
    }
  }, [notification]);

  return notification ? (
    <ApplicationEventBanner
      event={notification}
      onDismiss={() => setNotification(null)}
    />
  ) : null;
}

function ApplicationEventBanner({
  event,
  onDismiss,
}: {
  event: ApplicationEventMessage;
  onDismiss: () => void;
}) {
  const isFailure = event.status === 'failed' || event.success === false;
  const isComplete = event.type === 'app_deployment_completed';
  const title = getNotificationTitle(event);
  const detail = getNotificationDetail(event);
  const statusLabel = (event.status || event.type.replace(/^app_/, '')).replace(/_/g, ' ');

  return (
    <div
      className="fixed bottom-5 right-5 z-[9999] w-80 rounded-xl border border-purple-400/40 bg-[#7c3aed] text-white shadow-2xl transition-all duration-300 p-4 space-y-3"
      style={{ backdropFilter: 'blur(8px)' }}
    >
      <div className="flex items-start gap-3">
        <div className="flex-shrink-0 mt-0.5">
          {isFailure ? (
            <XCircle className="h-5 w-5 text-red-300" />
          ) : isComplete ? (
            <CheckCircle className="h-5 w-5 text-emerald-300" />
          ) : event.type === 'app_env_vars_updated' ? (
            <Save className="h-5 w-5 text-purple-100" />
          ) : (
            <Loader2 className="h-5 w-5 text-purple-200 animate-spin" />
          )}
        </div>

        <div className="flex-1 min-w-0">
          <p className="text-sm font-semibold text-white truncate flex items-center gap-1.5">
            <Rocket className="h-4 w-4 text-purple-200" />
            {title}
          </p>
          <p className="text-xs text-purple-100 mt-1 line-clamp-3 leading-relaxed">
            {detail}
          </p>
        </div>

        <button
          onClick={onDismiss}
          className="p-1 rounded text-purple-200 hover:text-white transition-colors flex-shrink-0"
          title="Dismiss"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="flex items-center justify-between border-t border-purple-400/30 pt-2 text-xs">
        <span className="inline-flex items-center gap-1 text-[10px] font-medium uppercase tracking-wider bg-white/10 px-2 py-0.5 rounded-full text-white">
          {!isComplete && event.type !== 'app_env_vars_updated' && (
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
          )}
          {statusLabel}
        </span>

        {event.deployment_id && (
          <Link
            href={`/deployments/${event.deployment_id}`}
            className="inline-flex items-center gap-1 text-xs text-white hover:underline transition-colors"
          >
            View details
            <ExternalLink className="h-3.5 w-3.5" />
          </Link>
        )}
      </div>
    </div>
  );
}

function getNotificationTitle(event: ApplicationEventMessage): string {
  if (event.type === 'app_env_vars_updated') return 'Environment variables saved';
  if (event.type === 'app_deployment_started') {
    return event.trigger === 'env_vars_update' ? 'Redeployment created' : 'Deployment created';
  }
  if (event.type === 'app_deployment_completed') {
    if (event.success === false || event.status === 'failed') return 'Deployment failed';
    return event.additional_data?.trigger === 'env_vars_update'
      ? 'Redeployment completed'
      : 'Deployment completed';
  }
  return event.additional_data?.trigger === 'env_vars_update'
    ? 'Redeployment update'
    : 'Deployment update';
}

function getNotificationDetail(event: ApplicationEventMessage): string {
  if (event.current_step) return event.current_step;
  if (event.type === 'app_env_vars_updated') {
    const vars = event.variables_count ?? 0;
    const secrets = event.secrets_count ?? 0;
    return `${vars} variables and ${secrets} secrets are saved. Redeploy to apply them.`;
  }
  if (event.type === 'app_deployment_started') return 'The job is queued and ready for the worker.';
  if (event.type === 'app_deployment_completed') {
    return event.success === false ? 'The job ended with an error.' : 'The latest deployment is live.';
  }
  return 'Progress updated.';
}
