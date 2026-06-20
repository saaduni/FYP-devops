'use client';

import { useState, useEffect } from 'react';
import { Card, CardHeader, CardTitle, CardContent, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { CheckCircle, XCircle, Loader2, Cloud, AlertCircle, Info } from 'lucide-react';

interface TenantStatus {
  tenant_created: boolean;
  account_id: string | null;
  account_name: string | null;
  status: string | null;
  created_at: string | null;
  error?: string;
}

export default function AWSSettingsPage() {
  const [tenant, setTenant] = useState<TenantStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchTenantStatus();
  }, []);

  const fetchTenantStatus = async () => {
    setLoading(true);
    setError(null);
    
    try {
      const response = await fetch('/api/settings/aws/tenant', {
        credentials: 'include',
        headers: {
          'Content-Type': 'application/json',
        },
      });

      if (!response.ok) {
        throw new Error('Failed to fetch tenant status');
      }

      const data = await response.json();
      setTenant(data);
    } catch (err) {
      console.error('Error fetching tenant status:', err);
      setError('Failed to load AWS tenant status');
    } finally {
      setLoading(false);
    }
  };

  const createTenant = async () => {
    setCreating(true);
    setError(null);
    
    try {
      const response = await fetch('/api/settings/aws/tenant', {
        method: 'POST',
        credentials: 'include',
        headers: {
          'Content-Type': 'application/json',
        },
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.detail || 'Failed to create tenant');
      }

      const data = await response.json();
      
      if (data.success) {
        // Refresh tenant status
        await fetchTenantStatus();
      }
    } catch (err: any) {
      console.error('Error creating tenant:', err);
      setError(err.message || 'Failed to create AWS tenant');
    } finally {
      setCreating(false);
    }
  };

  const deleteTenant = async () => {
    if (!confirm('Are you sure you want to delete your AWS tenant? This will remove the tenant configuration but not delete the AWS account.')) {
      return;
    }

    setDeleting(true);
    setError(null);
    
    try {
      const response = await fetch('/api/settings/aws/tenant', {
        method: 'DELETE',
        credentials: 'include',
        headers: {
          'Content-Type': 'application/json',
        },
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.detail || 'Failed to delete tenant');
      }

      // Refresh tenant status
      await fetchTenantStatus();
    } catch (err: any) {
      console.error('Error deleting tenant:', err);
      setError(err.message || 'Failed to delete AWS tenant');
    } finally {
      setDeleting(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-[400px]">
        <Loader2 className="h-8 w-8 animate-spin text-[var(--text-secondary)]" />
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-semibold text-[var(--text-primary)]">AWS Tenant</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-1">
          Manage your dedicated AWS account for deployments
        </p>
      </div>

      {error && (
        <div className="p-4 rounded-lg bg-[var(--status-error)]/10 border border-[var(--status-error)]/20 flex items-start gap-3">
          <AlertCircle className="h-5 w-5 text-[var(--status-error)] flex-shrink-0 mt-0.5" />
          <div>
            <p className="text-sm font-medium text-[var(--status-error)]">Error</p>
            <p className="text-sm text-[var(--status-error)]/80 mt-1">{error}</p>
          </div>
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Cloud className="h-5 w-5 text-[var(--accent-purple)]" />
            AWS Tenant Status
          </CardTitle>
          <CardDescription>
            Your dedicated AWS account managed by OpSynth
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          {tenant?.tenant_created ? (
            <>
              <div className="flex items-center gap-2">
                <CheckCircle className="h-5 w-5 text-[var(--status-success)]" />
                <span className="font-medium text-[var(--text-primary)]">Tenant Active</span>
              </div>
              
              <div className="space-y-3">
                <div className="flex justify-between items-center py-2 border-b border-[var(--border-default)]">
                  <span className="text-sm text-[var(--text-secondary)]">Account ID:</span>
                  <span className="text-sm font-mono text-[var(--text-primary)]">{tenant.account_id}</span>
                </div>
                <div className="flex justify-between items-center py-2 border-b border-[var(--border-default)]">
                  <span className="text-sm text-[var(--text-secondary)]">Account Name:</span>
                  <span className="text-sm text-[var(--text-primary)]">{tenant.account_name}</span>
                </div>
                <div className="flex justify-between items-center py-2 border-b border-[var(--border-default)]">
                  <span className="text-sm text-[var(--text-secondary)]">Status:</span>
                  <Badge variant="success">{tenant.status}</Badge>
                </div>
                {tenant.created_at && (
                  <div className="flex justify-between items-center py-2">
                    <span className="text-sm text-[var(--text-secondary)]">Created:</span>
                    <span className="text-sm text-[var(--text-primary)]">
                      {new Date(tenant.created_at).toLocaleDateString()}
                    </span>
                  </div>
                )}
              </div>

              <div className="pt-4 border-t border-[var(--border-default)]">
                <div className="flex items-start gap-3 p-4 rounded-lg bg-[var(--background-tertiary)]">
                  <Info className="h-5 w-5 text-[var(--accent-blue)] flex-shrink-0 mt-0.5" />
                  <div className="space-y-1">
                    <p className="text-sm font-medium text-[var(--text-primary)]">
                      What is an AWS Tenant?
                    </p>
                    <p className="text-sm text-[var(--text-secondary)]">
                      Your applications will be deployed to this dedicated AWS account.
                      All resources are isolated from other users, and you have complete control
                      over your deployments.
                    </p>
                  </div>
                </div>

                <Button
                  onClick={deleteTenant}
                  disabled={deleting}
                  variant="ghost"
                  className="w-full mt-4 border border-[var(--status-error)] text-[var(--status-error)] hover:bg-[var(--status-error)]/10"
                >
                  {deleting ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Removing Tenant...
                    </>
                  ) : (
                    <>
                      <XCircle className="h-4 w-4" />
                      Remove Tenant Configuration
                    </>
                  )}
                </Button>
              </div>
            </>
          ) : (
            <>
              <div className="flex items-center gap-2">
                <XCircle className="h-5 w-5 text-[var(--status-neutral)]" />
                <span className="font-medium text-[var(--text-primary)]">No Tenant Created</span>
              </div>

              <div className="space-y-4">
                <p className="text-sm text-[var(--text-secondary)]">
                  Create a dedicated AWS account to start deploying your applications.
                  This account will be managed by OpSynth and isolated from other users.
                </p>

                <div className="p-4 rounded-lg bg-[var(--background-tertiary)] space-y-3">
                  <p className="text-sm font-medium text-[var(--text-primary)]">
                    What you get:
                  </p>
                  <ul className="space-y-2 text-sm text-[var(--text-secondary)]">
                    <li className="flex items-start gap-2">
                      <CheckCircle className="h-4 w-4 text-[var(--status-success)] flex-shrink-0 mt-0.5" />
                      <span>Dedicated AWS account under OpSynth organization</span>
                    </li>
                    <li className="flex items-start gap-2">
                      <CheckCircle className="h-4 w-4 text-[var(--status-success)] flex-shrink-0 mt-0.5" />
                      <span>Complete isolation from other users</span>
                    </li>
                    <li className="flex items-start gap-2">
                      <CheckCircle className="h-4 w-4 text-[var(--status-success)] flex-shrink-0 mt-0.5" />
                      <span>Automatic resource management</span>
                    </li>
                    <li className="flex items-start gap-2">
                      <CheckCircle className="h-4 w-4 text-[var(--status-success)] flex-shrink-0 mt-0.5" />
                      <span>No AWS knowledge required</span>
                    </li>
                  </ul>
                </div>

                <Button
                  onClick={createTenant}
                  disabled={creating}
                  className="w-full bg-gradient-to-r from-[var(--accent-purple)] to-[var(--accent-blue)] hover:opacity-90"
                  size="lg"
                >
                  {creating ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Creating Tenant...
                    </>
                  ) : (
                    <>
                      <Cloud className="h-4 w-4" />
                      Create AWS Tenant
                    </>
                  )}
                </Button>

                <p className="text-xs text-[var(--text-tertiary)] text-center">
                  This process may take 1-2 minutes to complete
                </p>
              </div>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
