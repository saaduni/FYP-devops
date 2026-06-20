'use client';

import * as React from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { DeploymentCard } from './DeploymentCard';
import type { Deployment, Application, DeploymentStatus, PaginationInfo } from '@/types';
import { 
  Search, 
  Filter, 
  ChevronLeft, 
  ChevronRight,
  Calendar,
  X
} from 'lucide-react';

export interface DeploymentsListProps {
  deployments: Deployment[];
  pagination: PaginationInfo;
  applications: Application[];
  currentFilters: {
    appId?: string;
    envId?: string;
    status?: DeploymentStatus;
    startDate?: string;
    endDate?: string;
    page?: number;
  };
}

const STATUS_OPTIONS: { value: DeploymentStatus | 'all'; label: string }[] = [
  { value: 'all', label: 'All Statuses' },
  { value: 'pending', label: 'Pending' },
  { value: 'applying', label: 'Applying' },
  { value: 'succeeded', label: 'Succeeded' },
  { value: 'failed', label: 'Failed' },
  { value: 'rolled_back', label: 'Rolled Back' },
  { value: 'draft', label: 'Draft' },
];

/**
 * Deployments list component with filters and pagination
 * Client Component for interactivity
 * Requirements: 7.1
 */
export function DeploymentsList({
  deployments,
  pagination,
  applications,
  currentFilters,
}: DeploymentsListProps) {
  const router = useRouter();
  const searchParams = useSearchParams();

  // Local filter state
  const [appId, setAppId] = React.useState(currentFilters.appId || '');
  const [status, setStatus] = React.useState<DeploymentStatus | 'all'>(currentFilters.status || 'all');
  const [startDate, setStartDate] = React.useState(currentFilters.startDate || '');
  const [endDate, setEndDate] = React.useState(currentFilters.endDate || '');

  // Get environments for selected app
  const selectedApp = applications.find(app => app.appId === appId);
  const environments = selectedApp?.environments || [];

  // Update URL with filters
  const updateFilters = React.useCallback((newFilters: Record<string, string | undefined>) => {
    const params = new URLSearchParams(searchParams.toString());
    
    Object.entries(newFilters).forEach(([key, value]) => {
      if (value && value !== 'all') {
        params.set(key, value);
      } else {
        params.delete(key);
      }
    });
    
    // Reset to page 1 when filters change
    params.delete('page');
    
    router.push(`/deployments?${params.toString()}`);
  }, [router, searchParams]);

  // Handle filter changes
  const handleAppChange = (value: string) => {
    setAppId(value);
    updateFilters({ appId: value || undefined, envId: undefined });
  };

  const handleStatusChange = (value: string) => {
    setStatus(value as DeploymentStatus | 'all');
    updateFilters({ status: value === 'all' ? undefined : value });
  };

  const handleDateChange = (type: 'start' | 'end', value: string) => {
    if (type === 'start') {
      setStartDate(value);
      updateFilters({ startDate: value || undefined });
    } else {
      setEndDate(value);
      updateFilters({ endDate: value || undefined });
    }
  };

  // Handle pagination
  const handlePageChange = (newPage: number) => {
    const params = new URLSearchParams(searchParams.toString());
    params.set('page', newPage.toString());
    router.push(`/deployments?${params.toString()}`);
  };

  // Clear all filters
  const clearFilters = () => {
    setAppId('');
    setStatus('all');
    setStartDate('');
    setEndDate('');
    router.push('/deployments');
  };

  const hasActiveFilters = Boolean(appId || status !== 'all' || startDate || endDate);

  return (
    <div className="space-y-4">
      {/* Filter Bar */}
      <div className="flex flex-wrap items-center gap-4 p-4 rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)]">
        {/* Application Filter */}
        <div className="flex items-center gap-2">
          <Filter className="h-4 w-4 text-[var(--text-tertiary)]" />
          <select
            value={appId}
            onChange={(e) => handleAppChange(e.target.value)}
            className="h-10 px-3 rounded-md border border-[var(--border-default)] bg-[var(--background-primary)] text-sm text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)]"
            aria-label="Filter by application"
          >
            <option value="">All Applications</option>
            {applications.map((app) => (
              <option key={app.appId} value={app.appId}>
                {app.name}
              </option>
            ))}
          </select>
        </div>

        {/* Status Filter */}
        <select
          value={status}
          onChange={(e) => handleStatusChange(e.target.value)}
          className="h-10 px-3 rounded-md border border-[var(--border-default)] bg-[var(--background-primary)] text-sm text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)]"
          aria-label="Filter by status"
        >
          {STATUS_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>

        {/* Date Range Filter */}
        <div className="flex items-center gap-2">
          <Calendar className="h-4 w-4 text-[var(--text-tertiary)]" />
          <input
            type="date"
            value={startDate}
            onChange={(e) => handleDateChange('start', e.target.value)}
            className="h-10 px-3 rounded-md border border-[var(--border-default)] bg-[var(--background-primary)] text-sm text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)]"
            aria-label="Start date"
          />
          <span className="text-[var(--text-tertiary)]">to</span>
          <input
            type="date"
            value={endDate}
            onChange={(e) => handleDateChange('end', e.target.value)}
            className="h-10 px-3 rounded-md border border-[var(--border-default)] bg-[var(--background-primary)] text-sm text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)]"
            aria-label="End date"
          />
        </div>

        {/* Clear Filters */}
        {hasActiveFilters && (
          <Button variant="ghost" size="sm" onClick={clearFilters}>
            <X className="h-4 w-4" />
            Clear filters
          </Button>
        )}
      </div>

      {/* Results Count */}
      <div className="flex items-center justify-between">
        <p className="text-sm text-[var(--text-secondary)]">
          {pagination.total} deployment{pagination.total !== 1 ? 's' : ''} found
        </p>
      </div>

      {/* Deployments Table */}
      {deployments.length === 0 ? (
        <NoResults hasFilters={hasActiveFilters} onClear={clearFilters} />
      ) : (
        <div className="rounded-lg border border-[var(--border-default)] overflow-hidden">
          {/* Table Header */}
          <div className="grid grid-cols-[1fr_1fr_120px_120px_100px_100px] gap-4 px-4 py-3 bg-[var(--background-tertiary)] border-b border-[var(--border-default)] text-sm font-medium text-[var(--text-secondary)]">
            <div>Deployment</div>
            <div>Application / Environment</div>
            <div>Status</div>
            <div>Duration</div>
            <div>Region</div>
            <div>Actions</div>
          </div>
          
          {/* Table Body */}
          <div className="divide-y divide-[var(--border-default)]">
            {deployments.map((deployment) => (
              <DeploymentCard
                key={deployment.deploymentId}
                deployment={deployment}
                application={applications.find(app => app.appId === deployment.appId)}
              />
            ))}
          </div>
        </div>
      )}

      {/* Pagination */}
      {pagination.totalPages > 1 && (
        <div className="flex items-center justify-between">
          <p className="text-sm text-[var(--text-secondary)]">
            Page {pagination.page} of {pagination.totalPages}
          </p>
          <div className="flex gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => handlePageChange(pagination.page - 1)}
              disabled={pagination.page <= 1}
            >
              <ChevronLeft className="h-4 w-4" />
              Previous
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => handlePageChange(pagination.page + 1)}
              disabled={pagination.page >= pagination.totalPages}
            >
              Next
              <ChevronRight className="h-4 w-4" />
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

function NoResults({
  hasFilters,
  onClear,
}: {
  hasFilters: boolean;
  onClear: () => void;
}) {
  return (
    <div className="flex flex-col items-center justify-center py-12 px-4 rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)]">
      <Search className="h-8 w-8 text-[var(--text-tertiary)] mb-4" />
      <h3 className="text-lg font-medium text-[var(--text-primary)] mb-2">
        No deployments found
      </h3>
      <p className="text-sm text-[var(--text-secondary)] text-center max-w-md mb-4">
        {hasFilters
          ? 'No deployments match the current filters. Try adjusting your filters.'
          : 'No deployments have been created yet. Deploy an application to see it here.'}
      </p>
      {hasFilters && (
        <Button variant="secondary" onClick={onClear}>
          Clear filters
        </Button>
      )}
    </div>
  );
}

DeploymentsList.displayName = 'DeploymentsList';
