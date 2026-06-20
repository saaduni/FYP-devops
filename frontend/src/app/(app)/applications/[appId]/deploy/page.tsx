import { notFound } from 'next/navigation';
import { getApplication } from '@/lib/data/applications';
import { getAuthToken } from '@/lib/actions/auth';
import { DeployApplicationClient } from './DeployApplicationClient';
import type { Application } from '@/types';

interface DeployPageProps {
  params: Promise<{ appId: string }>;
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>;
}

/**
 * Deploy Application Page
 * Two-column layout with app preview and AI/Manual configuration
 */
export default async function DeployPage({ params, searchParams }: DeployPageProps) {
  const { appId } = await params;
  const query = await searchParams;
  const isPlaceholder = Boolean(query.creating);

  let application = await getApplication(appId).catch(() => null);

  // If app not found but we have URL params (newly created app), construct it
  if (!application && query.name) {
    application = {
      appId,
      tenantId: 'tenant-001',
      name: query.name as string,
      sourceType: (query.sourceType as 'github' | 'zip') || 'github',
      techStack: 'Auto-detect',
      createdByUserId: 'user-001',
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
      environments: [
        { envId: 'env-new-prod', name: 'Production', region: 'us-east-1', status: 'stopped' as const, desiredResources: { vcpu: 2, memoryGb: 4, minReplicas: 2, maxReplicas: 4 } },
      ],
      ...(query.repoOwner && query.repoName && {
        sourceRepo: {
          owner: query.repoOwner as string,
          repo: query.repoName as string,
          branch: (query.repoBranch as string) || 'main',
        },
      }),
    };
  }

  if (!application) {
    notFound();
  }

  const authToken = await getAuthToken();
  const mode = (query.mode === 'manual' ? 'manual' : 'ai') as 'ai' | 'manual';

  return (
    <DeployApplicationClient
      application={application}
      authToken={authToken}
      isPlaceholder={isPlaceholder}
      mode={mode}
    />
  );
}
