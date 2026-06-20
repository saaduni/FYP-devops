'use client';

import * as React from 'react';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import type { WizardData } from '../ApplicationWizard';
import type { SourceType } from '@/types';
import { Github, FileArchive, Upload, X, Check, ExternalLink } from 'lucide-react';

interface SourceConfigStepProps {
  data: WizardData;
  errors: Record<string, string>;
  onUpdate: (updates: Partial<WizardData>) => void;
}

/**
 * Source configuration step for application wizard
 * Supports GitHub repository connection or ZIP file upload
 * Requirements: 4.4
 */
export function SourceConfigStep({ data, errors, onUpdate }: SourceConfigStepProps) {
  const [isDragging, setIsDragging] = React.useState(false);
  const fileInputRef = React.useRef<HTMLInputElement>(null);

  const handleSourceTypeChange = (type: SourceType) => {
    onUpdate({
      sourceType: type,
      // Reset source-specific fields when switching
      repoOwner: type === 'github' ? data.repoOwner : '',
      repoName: type === 'github' ? data.repoName : '',
      repoBranch: type === 'github' ? data.repoBranch : 'main',
      zipFile: type === 'zip' ? data.zipFile : null,
    });
  };

  const handleFileDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);

    const file = e.dataTransfer.files[0];
    if (file && file.name.endsWith('.zip')) {
      onUpdate({ zipFile: file });
    }
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      onUpdate({ zipFile: file });
    }
  };

  const handleGitHubConnect = () => {
    // In a real implementation, this would initiate OAuth flow
    // For now, we'll just show the manual input fields
    const clientId = process.env.NEXT_PUBLIC_GITHUB_CLIENT_ID;
    if (clientId) {
      const redirectUri = `${window.location.origin}/github/callback?returnTo=/applications/new`;
      const scope = 'repo read:user';
      window.location.href = `https://github.com/login/oauth/authorize?client_id=${clientId}&redirect_uri=${encodeURIComponent(redirectUri)}&scope=${encodeURIComponent(scope)}`;
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-[var(--text-primary)] mb-1">
          Source Configuration
        </h2>
        <p className="text-sm text-[var(--text-secondary)]">
          Connect your code repository or upload a ZIP file
        </p>
      </div>

      {/* Source Type Selection */}
      <div className="grid gap-4 sm:grid-cols-2">
        <SourceTypeCard
          type="github"
          title="GitHub Repository"
          description="Connect to a GitHub repository for automatic deployments"
          icon={<Github className="h-6 w-6" />}
          selected={data.sourceType === 'github'}
          onSelect={() => handleSourceTypeChange('github')}
        />
        <SourceTypeCard
          type="zip"
          title="ZIP Upload"
          description="Upload a ZIP file containing your application code"
          icon={<FileArchive className="h-6 w-6" />}
          selected={data.sourceType === 'zip'}
          onSelect={() => handleSourceTypeChange('zip')}
        />
      </div>

      {/* GitHub Configuration */}
      {data.sourceType === 'github' && (
        <div className="space-y-4 pt-4 border-t border-[var(--border-default)]">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-medium text-[var(--text-primary)]">
              Repository Details
            </h3>
            <Button
              variant="secondary"
              size="sm"
              onClick={handleGitHubConnect}
              className="gap-2"
            >
              <Github className="h-4 w-4" />
              Connect GitHub
              <ExternalLink className="h-3 w-3" />
            </Button>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              label="Repository Owner"
              placeholder="username or organization"
              value={data.repoOwner}
              onChange={(e) => onUpdate({ repoOwner: e.target.value })}
              error={errors.repoOwner}
            />
            <Input
              label="Repository Name"
              placeholder="my-repo"
              value={data.repoName}
              onChange={(e) => onUpdate({ repoName: e.target.value })}
              error={errors.repoName}
            />
          </div>

          <Input
            label="Branch"
            placeholder="main"
            value={data.repoBranch}
            onChange={(e) => onUpdate({ repoBranch: e.target.value })}
          />

          {data.repoOwner && data.repoName && (
            <div className="flex items-center gap-2 p-3 rounded-md bg-[var(--background-tertiary)]">
              <Github className="h-4 w-4 text-[var(--text-secondary)]" />
              <span className="text-sm text-[var(--text-secondary)]">
                {data.repoOwner}/{data.repoName}
              </span>
              <span className="text-xs text-[var(--text-tertiary)]">
                ({data.repoBranch || 'main'})
              </span>
            </div>
          )}
        </div>
      )}

      {/* ZIP Upload */}
      {data.sourceType === 'zip' && (
        <div className="space-y-4 pt-4 border-t border-[var(--border-default)]">
          <h3 className="text-sm font-medium text-[var(--text-primary)]">
            Upload ZIP File
          </h3>

          {data.zipFile ? (
            <div className="flex items-center justify-between p-4 rounded-lg border border-[var(--border-default)] bg-[var(--background-tertiary)]">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-md bg-[var(--status-success)]/10 flex items-center justify-center">
                  <Check className="h-5 w-5 text-[var(--status-success)]" />
                </div>
                <div>
                  <p className="text-sm font-medium text-[var(--text-primary)]">
                    {data.zipFile.name}
                  </p>
                  <p className="text-xs text-[var(--text-tertiary)]">
                    {formatFileSize(data.zipFile.size)}
                  </p>
                </div>
              </div>
              <Button
                variant="ghost"
                size="icon"
                onClick={() => onUpdate({ zipFile: null })}
                aria-label="Remove file"
              >
                <X className="h-4 w-4" />
              </Button>
            </div>
          ) : (
            <div
              className={`
                relative flex flex-col items-center justify-center p-8 rounded-lg border-2 border-dashed transition-colors cursor-pointer
                ${
                  isDragging
                    ? 'border-[var(--accent-blue)] bg-[var(--accent-blue)]/5'
                    : 'border-[var(--border-default)] hover:border-[var(--border-hover)] bg-[var(--background-tertiary)]'
                }
              `}
              onDragOver={(e) => {
                e.preventDefault();
                setIsDragging(true);
              }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={handleFileDrop}
              onClick={() => fileInputRef.current?.click()}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".zip"
                onChange={handleFileSelect}
                className="hidden"
              />
              <Upload className="h-8 w-8 text-[var(--text-tertiary)] mb-3" />
              <p className="text-sm text-[var(--text-primary)] mb-1">
                Drag and drop your ZIP file here
              </p>
              <p className="text-xs text-[var(--text-tertiary)]">
                or click to browse
              </p>
            </div>
          )}

          {errors.zipFile && (
            <p className="text-xs text-[var(--status-error)]">
              {errors.zipFile}
            </p>
          )}

          <p className="text-xs text-[var(--text-tertiary)]">
            Maximum file size: 100MB. The ZIP should contain your application code at the root level.
          </p>
        </div>
      )}
    </div>
  );
}

function SourceTypeCard({
  type,
  title,
  description,
  icon,
  selected,
  onSelect,
}: {
  type: SourceType;
  title: string;
  description: string;
  icon: React.ReactNode;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      className={`
        relative flex flex-col items-start p-4 rounded-lg border-2 transition-all text-left
        ${
          selected
            ? 'border-[var(--accent-blue)] bg-[var(--accent-blue)]/5'
            : 'border-[var(--border-default)] hover:border-[var(--border-hover)] bg-[var(--background-tertiary)]'
        }
      `}
      aria-pressed={selected}
    >
      {selected && (
        <div className="absolute top-3 right-3 w-5 h-5 rounded-full bg-[var(--accent-blue)] flex items-center justify-center">
          <Check className="h-3 w-3 text-white" />
        </div>
      )}
      <div
        className={`
          w-12 h-12 rounded-lg flex items-center justify-center mb-3
          ${selected ? 'bg-[var(--accent-blue)]/10 text-[var(--accent-blue)]' : 'bg-[var(--background-hover)] text-[var(--text-secondary)]'}
        `}
      >
        {icon}
      </div>
      <h3 className="text-sm font-medium text-[var(--text-primary)] mb-1">
        {title}
      </h3>
      <p className="text-xs text-[var(--text-secondary)]">{description}</p>
    </button>
  );
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

SourceConfigStep.displayName = 'SourceConfigStep';
