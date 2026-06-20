'use client';

import * as React from 'react';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { ApplicationCard } from './ApplicationCard';
import type { Application } from '@/types';
import { Search, LayoutGrid, List, Filter } from 'lucide-react';

export interface ApplicationsListProps {
  applications: Application[];
}

type ViewMode = 'grid' | 'list';
type FilterType = 'all' | 'github' | 'zip';

/**
 * Applications list component with search, filter, and view toggle
 * Client Component for interactivity
 * Requirements: 4.1
 */
export function ApplicationsList({ applications }: ApplicationsListProps) {
  const [appList, setAppList] = React.useState<Application[]>(applications);
  const [searchQuery, setSearchQuery] = React.useState('');
  const [viewMode, setViewMode] = React.useState<ViewMode>('grid');
  const [filterType, setFilterType] = React.useState<FilterType>('all');

  // Keep local state in sync if the server sends new props (e.g. after refresh)
  React.useEffect(() => {
    setAppList(applications);
  }, [applications]);

  // Filter applications based on search query and filter type
  const filteredApplications = React.useMemo(() => {
    return appList.filter((app) => {
      // Search filter
      const matchesSearch =
        searchQuery === '' ||
        app.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
        app.description?.toLowerCase().includes(searchQuery.toLowerCase()) ||
        app.techStack.toLowerCase().includes(searchQuery.toLowerCase());

      // Source type filter
      const matchesFilter =
        filterType === 'all' || app.sourceType === filterType;

      return matchesSearch && matchesFilter;
    }).sort((left, right) => {
      const leftTimestamp = new Date(
        left.deploymentSummary?.activeDeployment?.createdAt ||
        left.deploymentSummary?.lastDeployedAt ||
        left.updatedAt,
      ).getTime();
      const rightTimestamp = new Date(
        right.deploymentSummary?.activeDeployment?.createdAt ||
        right.deploymentSummary?.lastDeployedAt ||
        right.updatedAt,
      ).getTime();
      return rightTimestamp - leftTimestamp;
    });
  }, [appList, searchQuery, filterType]);

  return (
    <div className="space-y-4">
      {/* Search and Filter Bar */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center gap-4">
        {/* Search Input */}
        <div className="relative flex-1 w-full sm:max-w-xs">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[var(--text-tertiary)]" />
          <Input
            placeholder="Search applications..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="pl-9"
          />
        </div>

        {/* Filter Dropdown */}
        <div className="flex items-center gap-2">
          <Filter className="h-4 w-4 text-[var(--text-tertiary)]" />
          <select
            value={filterType}
            onChange={(e) => setFilterType(e.target.value as FilterType)}
            className="h-10 px-3 rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] text-sm text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)]"
            aria-label="Filter by source type"
          >
            <option value="all">All Sources</option>
            <option value="github">GitHub</option>
            <option value="zip">ZIP Upload</option>
          </select>
        </div>

        {/* View Toggle */}
        <div className="flex items-center gap-1 ml-auto">
          <Button
            variant={viewMode === 'grid' ? 'secondary' : 'ghost'}
            size="icon"
            onClick={() => setViewMode('grid')}
            aria-label="Grid view"
            aria-pressed={viewMode === 'grid'}
          >
            <LayoutGrid className="h-4 w-4" />
          </Button>
          <Button
            variant={viewMode === 'list' ? 'secondary' : 'ghost'}
            size="icon"
            onClick={() => setViewMode('list')}
            aria-label="List view"
            aria-pressed={viewMode === 'list'}
          >
            <List className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {/* Results Count */}
      <p className="text-sm text-[var(--text-secondary)]">
        {filteredApplications.length} application{filteredApplications.length !== 1 ? 's' : ''}
        {searchQuery && ` matching "${searchQuery}"`}
      </p>

      {/* Applications Grid/List */}
      {filteredApplications.length === 0 ? (
        <NoResults searchQuery={searchQuery} onClear={() => setSearchQuery('')} />
      ) : viewMode === 'grid' ? (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {filteredApplications.map((app) => (
            <ApplicationCard key={app.appId} application={app} onDelete={() => setAppList((prev) => prev.filter((a) => a.appId !== app.appId))} />
          ))}
        </div>
      ) : (
        <div className="space-y-3">
          {filteredApplications.map((app) => (
            <ApplicationCard key={app.appId} application={app} variant="list" onDelete={() => setAppList((prev) => prev.filter((a) => a.appId !== app.appId))} />
          ))}
        </div>
      )}
    </div>
  );
}

function NoResults({
  searchQuery,
  onClear,
}: {
  searchQuery: string;
  onClear: () => void;
}) {
  return (
    <div className="flex flex-col items-center justify-center py-12 px-4 rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)]">
      <Search className="h-8 w-8 text-[var(--text-tertiary)] mb-4" />
      <h3 className="text-lg font-medium text-[var(--text-primary)] mb-2">
        No applications found
      </h3>
      <p className="text-sm text-[var(--text-secondary)] text-center max-w-md mb-4">
        {searchQuery
          ? `No applications match "${searchQuery}". Try a different search term.`
          : 'No applications match the current filters.'}
      </p>
      {searchQuery && (
        <Button variant="secondary" onClick={onClear}>
          Clear search
        </Button>
      )}
    </div>
  );
}

ApplicationsList.displayName = 'ApplicationsList';
