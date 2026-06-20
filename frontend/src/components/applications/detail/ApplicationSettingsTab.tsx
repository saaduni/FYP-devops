'use client';

import * as React from 'react';
import { useRouter } from 'next/navigation';
import { Card } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { updateApplication, deleteApplication } from '@/lib/actions/applications';
import type { Application } from '@/types';
import { Save, Trash2, AlertTriangle, Github, FileArchive } from 'lucide-react';
import { WebhookSettings } from '@/components/applications/WebhookSettings';

interface ApplicationSettingsTabProps {
  application: Application;
}

/**
 * Settings tab for application detail page
 * Allows editing application details and deletion
 * Requirements: 4.6, 4.7
 */
export function ApplicationSettingsTab({
  application,
}: ApplicationSettingsTabProps) {
  const router = useRouter();
  const [name, setName] = React.useState(application.name);
  const [description, setDescription] = React.useState(application.description || '');
  const [techStack, setTechStack] = React.useState(application.techStack);
  const [isSaving, setIsSaving] = React.useState(false);
  const [saveError, setSaveError] = React.useState<string | null>(null);
  const [saveSuccess, setSaveSuccess] = React.useState(false);

  const handleSave = async () => {
    setIsSaving(true);
    setSaveError(null);
    setSaveSuccess(false);

    const formData = new FormData();
    formData.set('name', name);
    formData.set('description', description);
    formData.set('techStack', techStack);

    const result = await updateApplication(application.appId, formData);

    if (result.success) {
      setSaveSuccess(true);
      setTimeout(() => setSaveSuccess(false), 3000);
    } else {
      setSaveError(result.error || 'Failed to save changes');
    }

    setIsSaving(false);
  };

  const hasChanges =
    name !== application.name ||
    description !== (application.description || '') ||
    techStack !== application.techStack;

  return (
    <div className="space-y-6 max-w-2xl">
      {/* General Settings */}
      <Card padding="lg">
        <h3 className="text-sm font-medium text-[var(--text-secondary)] mb-4">
          General Settings
        </h3>

        <div className="space-y-4">
          <Input
            label="Application Name"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />

          <div className="flex flex-col gap-1.5">
            <label className="text-sm font-medium text-[var(--text-secondary)]">
              Description
            </label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={3}
              className="flex w-full rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] px-3 py-2 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-blue)] resize-none"
            />
          </div>

          <Input
            label="Tech Stack"
            value={techStack}
            onChange={(e) => setTechStack(e.target.value)}
          />

          {saveError && (
            <div className="p-3 rounded-md bg-[var(--status-error)]/10 border border-[var(--status-error)]/20">
              <p className="text-sm text-[var(--status-error)]">{saveError}</p>
            </div>
          )}

          {saveSuccess && (
            <div className="p-3 rounded-md bg-[var(--status-success)]/10 border border-[var(--status-success)]/20">
              <p className="text-sm text-[var(--status-success)]">Changes saved successfully</p>
            </div>
          )}

          <div className="flex justify-end">
            <Button onClick={handleSave} loading={isSaving} disabled={!hasChanges}>
              <Save className="h-4 w-4" />
              Save Changes
            </Button>
          </div>
        </div>
      </Card>

      {/* Source Configuration (Read-only) */}
      <Card padding="lg">
        <h3 className="text-sm font-medium text-[var(--text-secondary)] mb-4">
          Source Configuration
        </h3>

        <div className="flex items-start gap-4">
          <div className="w-10 h-10 rounded-lg bg-[var(--background-tertiary)] flex items-center justify-center flex-shrink-0">
            {application.sourceType === 'github' ? (
              <Github className="h-5 w-5 text-[var(--text-secondary)]" />
            ) : (
              <FileArchive className="h-5 w-5 text-[var(--text-secondary)]" />
            )}
          </div>
          <div>
            <p className="text-sm font-medium text-[var(--text-primary)]">
              {application.sourceType === 'github' ? 'GitHub Repository' : 'ZIP Upload'}
            </p>
            {application.sourceType === 'github' && application.sourceRepo && (
              <p className="text-sm text-[var(--text-secondary)]">
                {application.sourceRepo.owner}/{application.sourceRepo.repo} ({application.sourceRepo.branch})
              </p>
            )}
            <p className="text-xs text-[var(--text-tertiary)] mt-2">
              Source configuration cannot be changed after creation.
            </p>
          </div>
        </div>
      </Card>

      {/* Webhook Configuration (only for GitHub apps) */}
      {application.sourceType === 'github' && (
        <WebhookSettings appId={application.appId} />
      )}

      {/* Danger Zone */}
      <DeleteApplicationSection application={application} />
    </div>
  );
}

function DeleteApplicationSection({ application }: { application: Application }) {
  const router = useRouter();
  const [showConfirm, setShowConfirm] = React.useState(false);
  const [confirmName, setConfirmName] = React.useState('');
  const [isDeleting, setIsDeleting] = React.useState(false);
  const [deleteError, setDeleteError] = React.useState<string | null>(null);

  const handleDelete = async () => {
    if (confirmName !== application.name) return;

    setIsDeleting(true);
    setDeleteError(null);

    try {
      const result = await deleteApplication(application.appId);
      if (!result.success) {
        setDeleteError(result.error || 'Failed to delete application');
        setIsDeleting(false);
      }
      // On success, the server action will redirect
    } catch (error) {
      // Redirect errors are thrown, so we need to rethrow them
      if (error instanceof Error && error.message === 'NEXT_REDIRECT') {
        throw error;
      }
      setDeleteError('An unexpected error occurred');
      setIsDeleting(false);
    }
  };

  return (
    <Card padding="lg" className="border-[var(--status-error)]/30">
      <div className="flex items-start gap-3 mb-4">
        <AlertTriangle className="h-5 w-5 text-[var(--status-error)] flex-shrink-0 mt-0.5" />
        <div>
          <h3 className="text-sm font-medium text-[var(--status-error)]">
            Danger Zone
          </h3>
          <p className="text-xs text-[var(--text-secondary)] mt-1">
            Deleting an application is permanent and cannot be undone.
          </p>
        </div>
      </div>

      {!showConfirm ? (
        <Button
          variant="danger"
          onClick={() => setShowConfirm(true)}
        >
          <Trash2 className="h-4 w-4" />
          Delete Application
        </Button>
      ) : (
        <div className="space-y-4 p-4 rounded-lg bg-[var(--status-error)]/5 border border-[var(--status-error)]/20">
          <p className="text-sm text-[var(--text-primary)]">
            This will permanently delete <strong>{application.name}</strong> and all associated environments and deployments.
          </p>

          <div>
            <label className="text-sm text-[var(--text-secondary)] block mb-2">
              Type <strong>{application.name}</strong> to confirm:
            </label>
            <Input
              value={confirmName}
              onChange={(e) => setConfirmName(e.target.value)}
              placeholder={application.name}
            />
          </div>

          {deleteError && (
            <div className="p-3 rounded-md bg-[var(--status-error)]/10 border border-[var(--status-error)]/20">
              <p className="text-sm text-[var(--status-error)]">{deleteError}</p>
            </div>
          )}

          <div className="flex items-center gap-2">
            <Button
              variant="ghost"
              onClick={() => {
                setShowConfirm(false);
                setConfirmName('');
                setDeleteError(null);
              }}
              disabled={isDeleting}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              onClick={handleDelete}
              disabled={confirmName !== application.name}
              loading={isDeleting}
            >
              <Trash2 className="h-4 w-4" />
              Delete Application
            </Button>
          </div>
        </div>
      )}
    </Card>
  );
}

ApplicationSettingsTab.displayName = 'ApplicationSettingsTab';
