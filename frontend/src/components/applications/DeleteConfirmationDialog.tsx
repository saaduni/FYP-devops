'use client';

import * as React from 'react';
import * as Dialog from '@radix-ui/react-dialog';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { deleteApplication } from '@/lib/actions/applications';
import { X, AlertTriangle, Trash2, Loader2 } from 'lucide-react';

interface DeleteConfirmationDialogProps {
  appId: string;
  appName: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onDeleted?: () => void;
}

type DeletionPhase = 'confirm' | 'deleting' | 'failed';

/**
 * Delete confirmation dialog for applications.
 *
 * The backend deletes Firestore documents immediately, so the app
 * disappears from the list as soon as the API returns success.
 * AWS cleanup continues in the Celery background.
 */
export function DeleteConfirmationDialog({
  appId,
  appName,
  open,
  onOpenChange,
  onDeleted,
}: DeleteConfirmationDialogProps) {
  const [confirmName, setConfirmName] = React.useState('');
  const [phase, setPhase] = React.useState<DeletionPhase>('confirm');
  const [error, setError] = React.useState<string | null>(null);

  const handleDelete = async () => {
    if (confirmName !== appName) return;
    setPhase('deleting');
    setError(null);

    try {
      const result = await deleteApplication(appId);
      if (!result.success) {
        setPhase('failed');
        setError(result.error || 'Failed to delete application');
        return;
      }
      // Firestore docs are already deleted by the backend.
      // Close the dialog immediately and let the parent refresh the list.
      onDeleted?.();
      onOpenChange(false);
    } catch {
      setPhase('failed');
      setError('An unexpected error occurred');
    }
  };

  const handleOpenChange = (newOpen: boolean) => {
    if (!newOpen) {
      setConfirmName('');
      setPhase('confirm');
      setError(null);
    }
    onOpenChange(newOpen);
  };

  const isConfirm = phase === 'confirm';
  const isDeleting = phase === 'deleting';
  const isFailed = phase === 'failed';

  return (
    <Dialog.Root open={open} onOpenChange={handleOpenChange}>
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
            <div className="w-10 h-10 rounded-full bg-[var(--status-error)]/10 flex items-center justify-center flex-shrink-0">
              <AlertTriangle className="h-5 w-5 text-[var(--status-error)]" />
            </div>
            <div>
              <Dialog.Title className="text-lg font-semibold text-[var(--text-primary)]">
                Delete Application
              </Dialog.Title>
              <Dialog.Description className="text-sm text-[var(--text-secondary)] mt-1">
                {isDeleting
                  ? 'Deleting application and queuing background cleanup...'
                  : 'This action cannot be undone. This will permanently delete the application and all associated data.'}
              </Dialog.Description>
            </div>
          </div>

          {/* Content */}
          <div className="space-y-4">
            {isConfirm && (
              <>
                <div className="p-4 rounded-lg bg-[var(--status-error)]/5 border border-[var(--status-error)]/20">
                  <p className="text-sm text-[var(--text-primary)]">
                    You are about to delete <strong className="text-[var(--status-error)]">{appName}</strong>.
                  </p>
                  <p className="text-xs text-[var(--text-secondary)] mt-2">
                    This will remove:
                  </p>
                  <ul className="text-xs text-[var(--text-secondary)] mt-1 list-disc list-inside">
                    <li>All environments and their configurations</li>
                    <li>All deployment history and logs</li>
                    <li>All associated AWS infrastructure resources (cleaned up in background)</li>
                  </ul>
                </div>

                <div>
                  <label className="text-sm text-[var(--text-secondary)] block mb-2">
                    Type <strong className="text-[var(--text-primary)]">{appName}</strong> to confirm:
                  </label>
                  <Input
                    value={confirmName}
                    onChange={(e) => setConfirmName(e.target.value)}
                    placeholder={appName}
                    autoComplete="off"
                    autoFocus
                  />
                </div>
              </>
            )}

            {isDeleting && (
              <div className="flex items-center gap-2 text-sm text-[var(--text-secondary)]">
                <Loader2 className="h-4 w-4 animate-spin" />
                <span>Deleting application...</span>
              </div>
            )}

            {isFailed && error && (
              <div className="p-3 rounded-md bg-[var(--status-error)]/10 border border-[var(--status-error)]/20">
                <p className="text-sm text-[var(--status-error)]">{error}</p>
              </div>
            )}
          </div>

          {/* Actions */}
          <div className="flex items-center justify-end gap-3 mt-6">
            {(isConfirm || isFailed) && (
              <Dialog.Close asChild>
                <Button variant="ghost">
                  {isFailed ? 'Close' : 'Cancel'}
                </Button>
              </Dialog.Close>
            )}
            {isConfirm && (
              <Button
                variant="danger"
                onClick={handleDelete}
                disabled={confirmName !== appName || isDeleting}
                loading={isDeleting}
              >
                <Trash2 className="h-4 w-4" />
                Delete Application
              </Button>
            )}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

DeleteConfirmationDialog.displayName = 'DeleteConfirmationDialog';
