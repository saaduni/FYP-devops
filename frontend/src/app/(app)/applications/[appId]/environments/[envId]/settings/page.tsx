import { notFound } from 'next/navigation';
import Link from 'next/link';
import { PageContainer } from '@/components/layout/PageContainer';
import { getApplication } from '@/lib/data/applications';
import { EnvironmentSettingsClient } from './EnvironmentSettingsClient';
import { ArrowLeft } from 'lucide-react';

interface EnvironmentSettingsPageProps {
  params: Promise<{ appId: string; envId: string }>;
}

/**
 * Environment Settings Page - Server Component
 * Allows users to view and modify environment configuration
 */
export default async function EnvironmentSettingsPage({
  params,
}: EnvironmentSettingsPageProps) {
  const { appId, envId } = await params;

  let application;
  try {
    application = await getApplication(appId);
  } catch (error) {
    notFound();
  }

  const environment = application.environments.find(
    (env) => env.envId === envId
  );

  if (!environment) {
    notFound();
  }

  return (
    <PageContainer>
      <div className="space-y-6">
        {/* Back Link */}
        <Link
          href={`/applications/${appId}`}
          className="inline-flex items-center gap-1 text-sm text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to {application.name}
        </Link>

        <EnvironmentSettingsClient
          application={application}
          environment={environment}
        />
      </div>
    </PageContainer>
  );
}
