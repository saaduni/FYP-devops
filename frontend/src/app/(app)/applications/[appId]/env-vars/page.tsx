'use client';

import { use } from 'react';
import EnvVarsManager from '@/components/applications/EnvVarsManager';

export default function EnvVarsPage({ params }: { params: Promise<{ appId: string }> }) {
  const { appId } = use(params);

  return (
    <div className="container mx-auto px-4 py-8">
      <EnvVarsManager appId={appId} />
    </div>
  );
}
