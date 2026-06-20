'use client';

import * as React from 'react';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import type { WizardData } from '../ApplicationWizard';
import { Github, FileArchive, Server, Cpu, HardDrive, MapPin, Check } from 'lucide-react';

interface ReviewStepProps {
  data: WizardData;
}

/**
 * Review step for application wizard
 * Shows summary of all configuration before creation
 * Requirements: 4.3
 */
export function ReviewStep({ data }: ReviewStepProps) {
  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-[var(--text-primary)] mb-1">
          Review & Create
        </h2>
        <p className="text-sm text-[var(--text-secondary)]">
          Review your application configuration before creating
        </p>
      </div>

      {/* Basic Info Section */}
      <ReviewSection title="Basic Information">
        <div className="grid gap-4 sm:grid-cols-2">
          <ReviewItem label="Application Name" value={data.name} />
          <ReviewItem label="Tech Stack" value={data.techStack} />
          {data.description && (
            <div className="sm:col-span-2">
              <ReviewItem label="Description" value={data.description} />
            </div>
          )}
        </div>
      </ReviewSection>

      {/* Source Configuration Section */}
      <ReviewSection title="Source Configuration">
        <div className="flex items-start gap-4">
          <div className="w-10 h-10 rounded-lg bg-[var(--background-tertiary)] flex items-center justify-center flex-shrink-0">
            {data.sourceType === 'github' ? (
              <Github className="h-5 w-5 text-[var(--text-secondary)]" />
            ) : (
              <FileArchive className="h-5 w-5 text-[var(--text-secondary)]" />
            )}
          </div>
          <div>
            <p className="text-sm font-medium text-[var(--text-primary)]">
              {data.sourceType === 'github' ? 'GitHub Repository' : 'ZIP Upload'}
            </p>
            {data.sourceType === 'github' ? (
              <p className="text-sm text-[var(--text-secondary)]">
                {data.repoOwner}/{data.repoName}
                <span className="text-[var(--text-tertiary)]">
                  {' '}
                  ({data.repoBranch || 'main'})
                </span>
              </p>
            ) : data.zipFile ? (
              <p className="text-sm text-[var(--text-secondary)]">
                {data.zipFile.name}
              </p>
            ) : (
              <p className="text-sm text-[var(--text-tertiary)]">
                No file selected
              </p>
            )}
          </div>
        </div>
      </ReviewSection>

      {/* Production Environment Section */}
      <ReviewSection title="Production Environment">
        <div className="space-y-3">
          {data.environments.map((env, index) => (
            <div
              key={index}
              className="flex items-center justify-between p-3 rounded-lg bg-[var(--background-tertiary)]"
            >
              <div className="flex items-center gap-3">
                <div className="w-8 h-8 rounded-md bg-[var(--accent-blue)]/10 flex items-center justify-center">
                  <Server className="h-4 w-4 text-[var(--accent-blue)]" />
                </div>
                <div>
                  <p className="text-sm font-medium text-[var(--text-primary)]">
                    {env.name}
                  </p>
                  <div className="flex items-center gap-2 text-xs text-[var(--text-tertiary)]">
                    <span className="flex items-center gap-1">
                      <MapPin className="h-3 w-3" />
                      {env.region}
                    </span>
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-3 text-xs text-[var(--text-secondary)]">
                <span className="flex items-center gap-1">
                  <Cpu className="h-3 w-3" />
                  {env.desiredResources.vcpu} vCPU
                </span>
                <span className="flex items-center gap-1">
                  <HardDrive className="h-3 w-3" />
                  {env.desiredResources.memoryGb} GB
                </span>
                <Badge variant="neutral" className="text-[10px]">
                  {env.desiredResources.minReplicas}-{env.desiredResources.maxReplicas} replicas
                </Badge>
              </div>
            </div>
          ))}
        </div>
      </ReviewSection>

      {/* Confirmation */}
      <div className="flex items-start gap-3 p-4 rounded-lg bg-[var(--status-success)]/5 border border-[var(--status-success)]/20">
        <div className="w-6 h-6 rounded-full bg-[var(--status-success)]/10 flex items-center justify-center flex-shrink-0 mt-0.5">
          <Check className="h-4 w-4 text-[var(--status-success)]" />
        </div>
        <div>
          <p className="text-sm font-medium text-[var(--text-primary)]">
            Ready to create
          </p>
          <p className="text-xs text-[var(--text-secondary)] mt-1">
            Click &quot;Create Application&quot; to set up your application. You can modify settings later from the application detail page.
          </p>
        </div>
      </div>
    </div>
  );
}

function ReviewSection({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-3">
      <h3 className="text-sm font-medium text-[var(--text-secondary)]">
        {title}
      </h3>
      <Card padding="md" className="bg-[var(--background-secondary)]">
        {children}
      </Card>
    </div>
  );
}

function ReviewItem({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-xs text-[var(--text-tertiary)] mb-1">{label}</p>
      <p className="text-sm text-[var(--text-primary)]">{value}</p>
    </div>
  );
}

ReviewStep.displayName = 'ReviewStep';
