'use client';

import * as React from 'react';
import { useRouter } from 'next/navigation';
import { Button } from '@/components/ui/button';
import { Check, X, Loader2 } from 'lucide-react';
import { cn } from '@/lib/utils';

/**
 * Approve / reject buttons for a deployment that has been paused at the
 * cost-approval gate. Single-purpose component shared by:
 *   - the application detail page banner
 *   - the live deploy page logs panel
 *   - per-row deployment cards in `ApplicationDeploymentsTab`
 *
 * Calls the same proxy endpoints that already exist:
 *   POST /api/deployments/[id]/approve
 *   POST /api/deployments/[id]/reject
 *
 * Disabled state and a one-shot in-flight indicator prevent double-submits
 * during the noticeable lag between the POST and the WebSocket status
 * update that retires the gate.
 */
export interface ApprovalActionButtonsProps {
  deploymentId: string;
  /**
   * Optional callback fired after a successful approve/reject. Useful for
   * pages that render local approval cards and want to dismiss them
   * optimistically before the next WebSocket message arrives.
   */
  onApproved?: () => void;
  onRejected?: () => void;
  /**
   * If true, refreshes the Next.js route after a successful action so any
   * server-rendered status surfaces (banner, badge, deployments tab)
   * re-fetch with the new state. Defaults to true.
   */
  refreshOnSuccess?: boolean;
  size?: 'sm' | 'md';
  className?: string;
  /** Render compact icon-only buttons (used inside dense rows). */
  iconOnly?: boolean;
}

export function ApprovalActionButtons({
  deploymentId,
  onApproved,
  onRejected,
  refreshOnSuccess = true,
  size = 'sm',
  className,
  iconOnly = false,
}: ApprovalActionButtonsProps) {
  const router = useRouter();
  const [pending, setPending] = React.useState<'approve' | 'reject' | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  const submit = React.useCallback(
    async (kind: 'approve' | 'reject') => {
      setPending(kind);
      setError(null);
      try {
        const response = await fetch(
          `/api/deployments/${encodeURIComponent(deploymentId)}/${kind}`,
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'include',
            body: JSON.stringify(
              kind === 'approve'
                ? { approved: true }
                : { approved: false },
            ),
          },
        );
        if (!response.ok) {
          const body = await response.json().catch(() => ({}));
          throw new Error(
            body?.error || body?.detail || `Failed to ${kind} deployment`,
          );
        }
        if (kind === 'approve') {
          onApproved?.();
        } else {
          onRejected?.();
        }
        if (refreshOnSuccess) {
          router.refresh();
        }
      } catch (err) {
        const message = err instanceof Error ? err.message : `Failed to ${kind}`;
        setError(message);
      } finally {
        setPending(null);
      }
    },
    [deploymentId, onApproved, onRejected, refreshOnSuccess, router],
  );

  const isApproving = pending === 'approve';
  const isRejecting = pending === 'reject';
  const disabled = pending !== null;

  return (
    <div className={cn('flex flex-col gap-1', className)}>
      <div className="flex items-center gap-2">
        <Button
          size={size}
          onClick={() => submit('approve')}
          disabled={disabled}
          className="bg-emerald-600 hover:bg-emerald-700 text-white disabled:opacity-60"
        >
          {isApproving ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Check className="h-3.5 w-3.5" />
          )}
          {!iconOnly && <span className="ml-1">Approve</span>}
        </Button>
        <Button
          size={size}
          variant="secondary"
          onClick={() => submit('reject')}
          disabled={disabled}
          className="text-red-400 hover:text-red-300 border-red-500/30 hover:bg-red-500/10 disabled:opacity-60"
        >
          {isRejecting ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <X className="h-3.5 w-3.5" />
          )}
          {!iconOnly && <span className="ml-1">Reject</span>}
        </Button>
      </div>
      {error && (
        <p className="text-xs text-red-400" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

ApprovalActionButtons.displayName = 'ApprovalActionButtons';
