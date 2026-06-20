'use client';

import * as React from 'react';
import * as Collapsible from '@radix-ui/react-collapsible';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { useRBAC } from '@/hooks/useRBAC';
import { 
  ChevronDown, 
  Code, 
  Copy, 
  Check,
  Eye,
  EyeOff,
  FileCode
} from 'lucide-react';
import { cn } from '@/lib/utils';

interface DiffViewerProps {
  planId: string;
  format?: 'terraform' | 'cloudformation';
}

/**
 * Mock function to fetch plan diff - in real app this would be an API call
 */
async function fetchPlanDiff(planId: string): Promise<string> {
  // This would be replaced with actual API call
  return `# Terraform Plan Output
# Plan: 3 to add, 1 to change, 0 to destroy.

+ resource "aws_instance" "web_server" {
    + ami                          = "ami-0c55b159cbfafe1f0"
    + instance_type                = "t3.medium"
    + key_name                     = "production-key"
    + vpc_security_group_ids       = (known after apply)
    + subnet_id                    = "subnet-12345678"
    + associate_public_ip_address  = true
    + tags = {
        + "Name"        = "web-server-prod"
        + "Environment" = "production"
      }
  }

~ resource "aws_security_group" "web_sg" {
    ~ ingress {
        ~ from_port   = 80
        ~ to_port     = 80
        + cidr_blocks = ["0.0.0.0/0"]
      }
  }

+ resource "aws_db_instance" "main" {
    + allocated_storage    = 20
    + storage_type         = "gp2"
    + engine               = "postgres"
    + engine_version       = "14.7"
    + instance_class       = "db.t3.micro"
    + identifier           = "main-db-prod"
    + username             = "admin"
    + password             = (sensitive value)
    + skip_final_snapshot  = true
  }

+ resource "aws_s3_bucket" "assets" {
    + bucket = "my-app-assets-prod"
    + acl    = "private"
    + tags = {
        + "Name"        = "assets-bucket"
        + "Environment" = "production"
      }
  }`;
}

/**
 * Syntax highlight diff line
 */
function highlightLine(line: string): React.ReactNode {
  // Addition
  if (line.startsWith('+')) {
    return (
      <span className="text-[var(--status-success)] bg-[var(--status-success)]/10 block px-2 -mx-2">
        {line}
      </span>
    );
  }
  // Deletion
  if (line.startsWith('-')) {
    return (
      <span className="text-[var(--status-error)] bg-[var(--status-error)]/10 block px-2 -mx-2">
        {line}
      </span>
    );
  }
  // Change indicator
  if (line.startsWith('~')) {
    return (
      <span className="text-[var(--status-warning)] bg-[var(--status-warning)]/10 block px-2 -mx-2">
        {line}
      </span>
    );
  }
  // Comment
  if (line.startsWith('#')) {
    return <span className="text-[var(--text-tertiary)]">{line}</span>;
  }
  // Resource block
  if (line.includes('resource "')) {
    return <span className="text-[var(--accent-blue)]">{line}</span>;
  }
  // Default
  return <span className="text-[var(--text-secondary)]">{line}</span>;
}

/**
 * DiffViewer Component
 * Displays infrastructure diff with syntax highlighting
 * Only visible to DevOps_Engineer and Admin roles
 * Requirements: 6.5
 */
export function DiffViewer({ planId, format = 'terraform' }: DiffViewerProps) {
  const { canViewDiffs } = useRBAC();
  const [isOpen, setIsOpen] = React.useState(false);
  const [diff, setDiff] = React.useState<string | null>(null);
  const [isLoading, setIsLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [copied, setCopied] = React.useState(false);
  const [showLineNumbers, setShowLineNumbers] = React.useState(true);

  // Don't render if user doesn't have permission
  if (!canViewDiffs) {
    return null;
  }

  const loadDiff = async () => {
    if (diff) return; // Already loaded
    
    setIsLoading(true);
    setError(null);
    
    try {
      const result = await fetchPlanDiff(planId);
      setDiff(result);
    } catch (err) {
      setError('Failed to load plan diff');
    } finally {
      setIsLoading(false);
    }
  };

  const handleOpenChange = (open: boolean) => {
    setIsOpen(open);
    if (open && !diff) {
      loadDiff();
    }
  };

  const handleCopy = async () => {
    if (!diff) return;
    
    try {
      await navigator.clipboard.writeText(diff);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.error('Failed to copy:', err);
    }
  };

  const lines = diff?.split('\n') || [];

  return (
    <Card padding="none" className="overflow-hidden">
      <Collapsible.Root open={isOpen} onOpenChange={handleOpenChange}>
        {/* Header - Trigger */}
        <Collapsible.Trigger asChild>
          <button
            className={cn(
              "w-full flex items-center justify-between px-4 py-3",
              "bg-[var(--background-tertiary)] hover:bg-[var(--background-hover)]",
              "border-b border-[var(--border-default)] transition-colors",
              "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-blue)] focus-visible:ring-inset"
            )}
          >
            <div className="flex items-center gap-3">
              <FileCode className="h-4 w-4 text-[var(--text-secondary)]" />
              <span className="text-sm font-medium text-[var(--text-primary)]">
                Infrastructure Diff
              </span>
              <span className="text-xs text-[var(--text-tertiary)] bg-[var(--background-secondary)] px-2 py-0.5 rounded-full capitalize">
                {format}
              </span>
            </div>
            <ChevronDown
              className={cn(
                "h-4 w-4 text-[var(--text-tertiary)] transition-transform duration-200",
                isOpen && "rotate-180"
              )}
            />
          </button>
        </Collapsible.Trigger>

        {/* Content */}
        <Collapsible.Content className="data-[state=open]:animate-slideDown data-[state=closed]:animate-slideUp">
          {/* Toolbar */}
          <div className="flex items-center justify-between px-4 py-2 border-b border-[var(--border-default)] bg-[var(--background-secondary)]">
            <div className="flex items-center gap-2">
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setShowLineNumbers(!showLineNumbers)}
                className="h-7 px-2"
              >
                {showLineNumbers ? (
                  <EyeOff className="h-3.5 w-3.5 mr-1" />
                ) : (
                  <Eye className="h-3.5 w-3.5 mr-1" />
                )}
                <span className="text-xs">Line #</span>
              </Button>
            </div>
            <Button
              variant="ghost"
              size="sm"
              onClick={handleCopy}
              disabled={!diff}
              className="h-7 px-2"
            >
              {copied ? (
                <Check className="h-3.5 w-3.5 mr-1 text-[var(--status-success)]" />
              ) : (
                <Copy className="h-3.5 w-3.5 mr-1" />
              )}
              <span className="text-xs">{copied ? 'Copied!' : 'Copy'}</span>
            </Button>
          </div>

          {/* Diff Content */}
          <div className="overflow-x-auto">
            {isLoading && (
              <div className="p-8 text-center">
                <div className="inline-flex items-center gap-2 text-sm text-[var(--text-secondary)]">
                  <div className="h-4 w-4 border-2 border-[var(--text-tertiary)] border-t-transparent rounded-full animate-spin" />
                  Loading diff...
                </div>
              </div>
            )}

            {error && (
              <div className="p-4 text-center">
                <p className="text-sm text-[var(--status-error)]">{error}</p>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={loadDiff}
                  className="mt-2"
                >
                  Retry
                </Button>
              </div>
            )}

            {diff && !isLoading && !error && (
              <pre className="p-4 text-xs font-mono leading-relaxed overflow-x-auto">
                <code>
                  {lines.map((line, index) => (
                    <div key={index} className="flex">
                      {showLineNumbers && (
                        <span className="select-none text-[var(--text-tertiary)] w-10 pr-4 text-right flex-shrink-0">
                          {index + 1}
                        </span>
                      )}
                      <span className="flex-1 whitespace-pre">
                        {highlightLine(line)}
                      </span>
                    </div>
                  ))}
                </code>
              </pre>
            )}
          </div>

          {/* Legend */}
          {diff && !isLoading && !error && (
            <div className="flex items-center gap-4 px-4 py-2 border-t border-[var(--border-default)] bg-[var(--background-tertiary)]">
              <span className="text-xs text-[var(--text-tertiary)]">Legend:</span>
              <div className="flex items-center gap-1">
                <span className="w-3 h-3 rounded bg-[var(--status-success)]/20 border border-[var(--status-success)]/40" />
                <span className="text-xs text-[var(--text-secondary)]">Add</span>
              </div>
              <div className="flex items-center gap-1">
                <span className="w-3 h-3 rounded bg-[var(--status-warning)]/20 border border-[var(--status-warning)]/40" />
                <span className="text-xs text-[var(--text-secondary)]">Change</span>
              </div>
              <div className="flex items-center gap-1">
                <span className="w-3 h-3 rounded bg-[var(--status-error)]/20 border border-[var(--status-error)]/40" />
                <span className="text-xs text-[var(--text-secondary)]">Remove</span>
              </div>
            </div>
          )}
        </Collapsible.Content>
      </Collapsible.Root>
    </Card>
  );
}

DiffViewer.displayName = 'DiffViewer';
