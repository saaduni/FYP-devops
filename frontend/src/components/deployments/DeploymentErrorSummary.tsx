'use client';

import * as React from 'react';
import Link from 'next/link';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { AlertTriangle, MessageSquare, Lightbulb, ChevronDown, ChevronUp } from 'lucide-react';

export interface DeploymentErrorSummaryProps {
  errorDetails: string;
  deploymentId: string;
  suggestedFixes?: string[];
}

/**
 * Error summary component for failed deployments
 * Displays error details and AI-generated suggested fixes
 * Requirements: 7.5
 */
export function DeploymentErrorSummary({
  errorDetails,
  deploymentId,
  suggestedFixes,
}: DeploymentErrorSummaryProps) {
  const [showFullError, setShowFullError] = React.useState(false);
  
  // Parse error details to extract key information
  const errorLines = errorDetails.split('\n').filter(line => line.trim());
  const shortError = errorLines.slice(0, 3).join('\n');
  const hasMoreLines = errorLines.length > 3;

  // Generate AI-suggested fixes based on common error patterns
  const generatedFixes = React.useMemo(() => {
    if (suggestedFixes && suggestedFixes.length > 0) {
      return suggestedFixes;
    }
    
    // Generate suggestions based on error content
    const fixes: string[] = [];
    const lowerError = errorDetails.toLowerCase();
    
    if (lowerError.includes('permission') || lowerError.includes('access denied')) {
      fixes.push('Check IAM permissions for the deployment role');
      fixes.push('Verify AWS credentials are correctly configured');
    }
    
    if (lowerError.includes('timeout')) {
      fixes.push('Increase timeout settings for the deployment');
      fixes.push('Check network connectivity to AWS services');
    }
    
    if (lowerError.includes('resource') && lowerError.includes('limit')) {
      fixes.push('Request a service quota increase from AWS');
      fixes.push('Review and optimize resource allocation');
    }
    
    if (lowerError.includes('terraform') || lowerError.includes('state')) {
      fixes.push('Check Terraform state file for inconsistencies');
      fixes.push('Run terraform plan to verify changes');
    }
    
    if (lowerError.includes('docker') || lowerError.includes('container')) {
      fixes.push('Verify Docker image exists and is accessible');
      fixes.push('Check container health check configuration');
    }
    
    if (fixes.length === 0) {
      fixes.push('Review the full error logs for more details');
      fixes.push('Contact support if the issue persists');
    }
    
    return fixes;
  }, [errorDetails, suggestedFixes]);

  return (
    <Card padding="none" className="border-[var(--status-error)]/30">
      {/* Error Header */}
      <div className="flex items-start gap-4 p-4 border-b border-[var(--border-default)]">
        <div className="flex-shrink-0 w-10 h-10 rounded-full bg-[var(--status-error)]/10 flex items-center justify-center">
          <AlertTriangle className="h-5 w-5 text-[var(--status-error)]" />
        </div>
        <div className="flex-1 min-w-0">
          <h3 className="text-lg font-semibold text-[var(--status-error)]">
            Deployment Failed
          </h3>
          <p className="text-sm text-[var(--text-secondary)] mt-1">
            The deployment encountered an error and could not complete.
          </p>
        </div>
      </div>

      {/* Error Details */}
      <div className="p-4 border-b border-[var(--border-default)]">
        <h4 className="text-sm font-medium text-[var(--text-primary)] mb-2">
          Error Details
        </h4>
        <div className="p-3 rounded-lg bg-[var(--background-tertiary)] font-mono text-sm">
          <pre className="whitespace-pre-wrap text-[var(--status-error)]">
            {showFullError ? errorDetails : shortError}
          </pre>
          {hasMoreLines && (
            <button
              onClick={() => setShowFullError(!showFullError)}
              className="mt-2 flex items-center gap-1 text-xs text-[var(--text-tertiary)] hover:text-[var(--text-secondary)]"
            >
              {showFullError ? (
                <>
                  <ChevronUp className="h-3 w-3" />
                  Show less
                </>
              ) : (
                <>
                  <ChevronDown className="h-3 w-3" />
                  Show more ({errorLines.length - 3} more lines)
                </>
              )}
            </button>
          )}
        </div>
      </div>

      {/* AI Suggested Fixes */}
      <div className="p-4">
        <div className="flex items-center gap-2 mb-3">
          <Lightbulb className="h-4 w-4 text-[var(--status-warning)]" />
          <h4 className="text-sm font-medium text-[var(--text-primary)]">
            Suggested Fixes
          </h4>
        </div>
        <ul className="space-y-2">
          {generatedFixes.map((fix, index) => (
            <li 
              key={index}
              className="flex items-start gap-2 text-sm text-[var(--text-secondary)]"
            >
              <span className="text-[var(--text-tertiary)]">•</span>
              {fix}
            </li>
          ))}
        </ul>

        {/* Action Buttons */}
        <div className="flex items-center gap-3 mt-4 pt-4 border-t border-[var(--border-default)]">
          <Link href={`/deployments/${deploymentId}/logs`}>
            <Button variant="secondary" size="sm">
              View Full Logs
            </Button>
          </Link>
          <Link href="/chat">
            <Button variant="secondary" size="sm">
              <MessageSquare className="h-4 w-4" />
              Ask AI for Help
            </Button>
          </Link>
        </div>
      </div>
    </Card>
  );
}

DeploymentErrorSummary.displayName = 'DeploymentErrorSummary';
