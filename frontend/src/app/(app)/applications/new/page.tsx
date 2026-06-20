import { PageContainer } from '@/components/layout/PageContainer';
import { NewApplicationFlow } from '@/components/applications/NewApplicationFlow';

/**
 * Create Application Page
 * Simplified flow: Source selection → Project name → Deploy
 */
export default function NewApplicationPage() {
  return (
    <PageContainer maxWidth="lg">
      <div className="space-y-8">
        {/* Header */}
        <div className="text-center">
          <h1 className="text-2xl font-semibold text-foreground">
            New Project
          </h1>
          <p className="text-foreground-secondary mt-1">
            Import your code and deploy in minutes
          </p>
        </div>

        {/* Flow */}
        <NewApplicationFlow />
      </div>
    </PageContainer>
  );
}
