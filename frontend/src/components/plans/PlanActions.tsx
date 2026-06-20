'use client';

import * as React from 'react';
import * as Dialog from '@radix-ui/react-dialog';
import { useRouter } from 'next/navigation';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { useRBAC } from '@/hooks/useRBAC';
import { approvePlan, discardPlan } from '@/lib/actions/deployments';
import { 
  X, 
  Rocket, 
  MessageSquare, 
  Trash2, 
  AlertTriangle,
  CheckCircle
} from 'lucide-react';
import type { PlanStatus } from '@/types';

interface PlanActionsProps {
  planId: string;
  status: PlanStatus;
  sessionId?: string;
}

/**
 * Confirmation Dialog Component
 */
interface ConfirmDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description: string;
  confirmLabel: string;
  confirmVariant: 'primary' | 'danger';
  onConfirm: () => void;
  isLoading: boolean;
  icon: React.ReactNode;
}

function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmLabel,
  confirmVariant,
  onConfirm,
  isLoading,
  icon,
}: ConfirmDialogProps) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-black/50 backdrop-blur-sm z-50" />
        <Dialog.Content className="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 w-full max-w-md bg-[var(--background-secondary)] border border-[var(--border-default)] rounded-lg shadow-xl z-50 p-6">
          {/* Close Button */}
          <Dialog.Close asChild>
            <button
              className="absolute right-4 top-4 p-1 rounded-md text-[var(--text-tertiary)] hover:text-[var(--text-primary)] hover:bg-[var(--background-hover)] transition-colors"
              aria-label="Close"
            >
              <X className="h-4 w-4" />
            </button>
          </Dialog.Close>

          {/* Header */}
          <div className="flex items-start gap-4 mb-6">
            <div className={`w-10 h-10 rounded-full flex items-center justify-center flex-shrink-0 ${
              confirmVariant === 'danger' 
                ? 'bg-[var(--status-error)]/10' 
                : 'bg-[var(--status-success)]/10'
            }`}>
              {icon}
            </div>
            <div>
              <Dialog.Title className="text-lg font-semibold text-[var(--text-primary)]">
                {title}
              </Dialog.Title>
              <Dialog.Description className="text-sm text-[var(--text-secondary)] mt-1">
                {description}
              </Dialog.Description>
            </div>
          </div>

          {/* Actions */}
          <div className="flex items-center justify-end gap-3">
            <Dialog.Close asChild>
              <Button variant="ghost" disabled={isLoading}>
                Cancel
              </Button>
            </Dialog.Close>
            <Button
              variant={confirmVariant}
              onClick={onConfirm}
              loading={isLoading}
            >
              {confirmLabel}
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

/**
 * PlanActions Component
 * Provides actions for deployment plans: Approve & Deploy, Request Changes, Discard
 * Requirements: 6.6, 6.7
 */
export function PlanActions({ planId, status, sessionId }: PlanActionsProps) {
  const router = useRouter();
  const { canDeploy, can } = useRBAC();
  
  const [showApproveDialog, setShowApproveDialog] = React.useState(false);
  const [showDiscardDialog, setShowDiscardDialog] = React.useState(false);
  const [isApproving, setIsApproving] = React.useState(false);
  const [isDiscarding, setIsDiscarding] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  // Check if plan can be approved
  const canApprove = status === 'ready_for_approval' && can('approve', 'plans');
  const canDiscard = status !== 'approved' && status !== 'obsolete';
  const canRequestChanges = status === 'ready_for_approval' && sessionId;

  const handleApprove = async () => {
    setIsApproving(true);
    setError(null);

    try {
      const result = await approvePlan(planId);
      if (!result.success) {
        setError(result.error || 'Failed to approve plan');
        setIsApproving(false);
      }
      // On success, the server action will redirect
    } catch (err) {
      // Redirect errors are thrown, so we need to rethrow them
      if (err instanceof Error && err.message === 'NEXT_REDIRECT') {
        throw err;
      }
      setError('An unexpected error occurred');
      setIsApproving(false);
    }
  };

  const handleDiscard = async () => {
    setIsDiscarding(true);
    setError(null);

    try {
      const result = await discardPlan(planId);
      if (!result.success) {
        setError(result.error || 'Failed to discard plan');
        setIsDiscarding(false);
      } else {
        setShowDiscardDialog(false);
        // Navigate back to chat or dashboard
        if (sessionId) {
          router.push(`/chat/${sessionId}`);
        } else {
          router.push('/chat');
        }
      }
    } catch (err) {
      setError('An unexpected error occurred');
      setIsDiscarding(false);
    }
  };

  const handleRequestChanges = () => {
    if (sessionId) {
      router.push(`/chat/${sessionId}`);
    } else {
      router.push('/chat');
    }
  };

  return (
    <Card padding="none" className="overflow-hidden">
      {/* Header */}
      <div className="px-4 py-3 border-b border-[var(--border-default)] bg-[var(--background-tertiary)]">
        <h3 className="text-sm font-medium text-[var(--text-primary)]">
          Actions
        </h3>
      </div>

      {/* Content */}
      <div className="p-4 space-y-3">
        {/* Error message */}
        {error && (
          <div className="p-3 rounded-md bg-[var(--status-error)]/10 border border-[var(--status-error)]/20 mb-3">
            <p className="text-sm text-[var(--status-error)]">{error}</p>
          </div>
        )}

        {/* Approve & Deploy */}
        {canApprove && (
          <Button
            variant="primary"
            className="w-full justify-center"
            onClick={() => setShowApproveDialog(true)}
            disabled={!canDeploy}
          >
            <Rocket className="h-4 w-4" />
            Approve & Deploy
          </Button>
        )}

        {/* Request Changes */}
        {canRequestChanges && (
          <Button
            variant="secondary"
            className="w-full justify-center"
            onClick={handleRequestChanges}
          >
            <MessageSquare className="h-4 w-4" />
            Request Changes
          </Button>
        )}

        {/* Discard Plan */}
        {canDiscard && (
          <Button
            variant="ghost"
            className="w-full justify-center text-[var(--status-error)] hover:bg-[var(--status-error)]/10"
            onClick={() => setShowDiscardDialog(true)}
          >
            <Trash2 className="h-4 w-4" />
            Discard Plan
          </Button>
        )}

        {/* Status messages */}
        {status === 'approved' && (
          <div className="flex items-center gap-2 p-3 rounded-lg bg-[var(--status-success)]/10 border border-[var(--status-success)]/20">
            <CheckCircle className="h-4 w-4 text-[var(--status-success)]" />
            <span className="text-sm text-[var(--status-success)]">
              This plan has been approved and deployed
            </span>
          </div>
        )}

        {status === 'obsolete' && (
          <div className="flex items-center gap-2 p-3 rounded-lg bg-[var(--text-tertiary)]/10 border border-[var(--text-tertiary)]/20">
            <AlertTriangle className="h-4 w-4 text-[var(--text-tertiary)]" />
            <span className="text-sm text-[var(--text-tertiary)]">
              This plan is obsolete and can no longer be used
            </span>
          </div>
        )}

        {status === 'draft' && (
          <div className="flex items-center gap-2 p-3 rounded-lg bg-[var(--status-warning)]/10 border border-[var(--status-warning)]/20">
            <AlertTriangle className="h-4 w-4 text-[var(--status-warning)]" />
            <span className="text-sm text-[var(--status-warning)]">
              This plan is still in draft and not ready for approval
            </span>
          </div>
        )}

        {!canDeploy && status === 'ready_for_approval' && (
          <p className="text-xs text-[var(--text-tertiary)] text-center">
            You don&apos;t have permission to approve deployments
          </p>
        )}
      </div>

      {/* Approve Confirmation Dialog */}
      <ConfirmDialog
        open={showApproveDialog}
        onOpenChange={setShowApproveDialog}
        title="Approve & Deploy"
        description="This will approve the deployment plan and immediately start the deployment process. This action cannot be undone."
        confirmLabel="Approve & Deploy"
        confirmVariant="primary"
        onConfirm={handleApprove}
        isLoading={isApproving}
        icon={<Rocket className="h-5 w-5 text-[var(--status-success)]" />}
      />

      {/* Discard Confirmation Dialog */}
      <ConfirmDialog
        open={showDiscardDialog}
        onOpenChange={setShowDiscardDialog}
        title="Discard Plan"
        description="Are you sure you want to discard this deployment plan? This action cannot be undone."
        confirmLabel="Discard Plan"
        confirmVariant="danger"
        onConfirm={handleDiscard}
        isLoading={isDiscarding}
        icon={<AlertTriangle className="h-5 w-5 text-[var(--status-error)]" />}
      />
    </Card>
  );
}

PlanActions.displayName = 'PlanActions';
