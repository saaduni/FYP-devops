'use client';

import * as React from 'react';
import { useRouter } from 'next/navigation';
import { Button } from '@/components/ui/button';
import { rollbackDeployment, cancelDeployment } from '@/lib/actions/deployments';
import type { Deployment } from '@/types';
import { RotateCcw, XCircle, AlertTriangle } from 'lucide-react';

export interface DeploymentActionsProps {
  deployment: Deployment;
  canRollback: boolean;
}

/**
 * Deployment action buttons with confirmation dialogs
 * Shows rollback button for succeeded deployments
 * Requirements: 7.6
 */
export function DeploymentActions({
  deployment,
  canRollback,
}: DeploymentActionsProps) {
  const router = useRouter();
  const [showRollbackDialog, setShowRollbackDialog] = React.useState(false);
  const [showCancelDialog, setShowCancelDialog] = React.useState(false);
  const [isLoading, setIsLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const isRunning = deployment.status === 'applying' || deployment.status === 'pending';

  const handleRollback = async () => {
    setIsLoading(true);
    setError(null);
    
    try {
      const result = await rollbackDeployment(deployment.deploymentId, deployment.deploymentId);
      if (!result.success) {
        setError(result.error || 'Failed to rollback deployment');
      }
      // Redirect happens in the server action
    } catch (err) {
      setError('An unexpected error occurred');
    } finally {
      setIsLoading(false);
      setShowRollbackDialog(false);
    }
  };

  const handleCancel = async () => {
    setIsLoading(true);
    setError(null);
    
    try {
      const result = await cancelDeployment(deployment.deploymentId);
      if (!result.success) {
        setError(result.error || 'Failed to cancel deployment');
      } else {
        router.refresh();
      }
    } catch (err) {
      setError('An unexpected error occurred');
    } finally {
      setIsLoading(false);
      setShowCancelDialog(false);
    }
  };

  return (
    <>
      <div className="flex items-center gap-2">
        {canRollback && (
          <Button 
            variant="secondary"
            onClick={() => setShowRollbackDialog(true)}
          >
            <RotateCcw className="h-4 w-4" />
            Rollback
          </Button>
        )}
        {isRunning && (
          <Button 
            variant="danger"
            onClick={() => setShowCancelDialog(true)}
          >
            <XCircle className="h-4 w-4" />
            Cancel
          </Button>
        )}
      </div>

      {/* Rollback Confirmation Dialog */}
      {showRollbackDialog && (
        <ConfirmationDialog
          title="Rollback Deployment"
          description="Are you sure you want to rollback this deployment? This will create a new deployment that reverts to the previous infrastructure state."
          confirmLabel="Rollback"
          confirmVariant="danger"
          isLoading={isLoading}
          error={error}
          onConfirm={handleRollback}
          onCancel={() => setShowRollbackDialog(false)}
        />
      )}

      {/* Cancel Confirmation Dialog */}
      {showCancelDialog && (
        <ConfirmationDialog
          title="Cancel Deployment"
          description="Are you sure you want to cancel this deployment? This may leave your infrastructure in an inconsistent state."
          confirmLabel="Cancel Deployment"
          confirmVariant="danger"
          isLoading={isLoading}
          error={error}
          onConfirm={handleCancel}
          onCancel={() => setShowCancelDialog(false)}
        />
      )}
    </>
  );
}

interface ConfirmationDialogProps {
  title: string;
  description: string;
  confirmLabel: string;
  confirmVariant?: 'primary' | 'danger';
  isLoading: boolean;
  error: string | null;
  onConfirm: () => void;
  onCancel: () => void;
}

function ConfirmationDialog({
  title,
  description,
  confirmLabel,
  confirmVariant = 'danger',
  isLoading,
  error,
  onConfirm,
  onCancel,
}: ConfirmationDialogProps) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      {/* Backdrop */}
      <div 
        className="absolute inset-0 bg-black/50 backdrop-blur-sm"
        onClick={onCancel}
      />
      
      {/* Dialog */}
      <div className="relative z-10 w-full max-w-md p-6 rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] shadow-xl">
        <div className="flex items-start gap-4">
          <div className="flex-shrink-0 w-10 h-10 rounded-full bg-[var(--status-warning)]/10 flex items-center justify-center">
            <AlertTriangle className="h-5 w-5 text-[var(--status-warning)]" />
          </div>
          <div className="flex-1">
            <h3 className="text-lg font-semibold text-[var(--text-primary)]">
              {title}
            </h3>
            <p className="mt-2 text-sm text-[var(--text-secondary)]">
              {description}
            </p>
          </div>
        </div>

        {error && (
          <div className="mt-4 p-3 rounded-lg bg-[var(--status-error)]/10 border border-[var(--status-error)]/20">
            <p className="text-sm text-[var(--status-error)]">{error}</p>
          </div>
        )}

        <div className="mt-6 flex justify-end gap-3">
          <Button 
            variant="secondary" 
            onClick={onCancel}
            disabled={isLoading}
          >
            Cancel
          </Button>
          <Button 
            variant={confirmVariant}
            onClick={onConfirm}
            loading={isLoading}
          >
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}

DeploymentActions.displayName = 'DeploymentActions';
