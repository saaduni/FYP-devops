'use client';

import * as React from 'react';
import { ChevronRight, ChevronDown, Folder, FolderOpen, Circle, CircleDot, GitBranch } from 'lucide-react';

interface TreeNode {
  path: string;
  depth: number;
}

interface RepoTreeSelectorProps {
  appId: string;
  repoName: string;
  selectedPath: string;
  onSelect: (path: string) => void;
  onLoadingChange?: (loading: boolean) => void;
}

function buildTree(directories: TreeNode[]) {
  const root: { name: string; path: string; children: any[] } = { name: '', path: '', children: [] };
  const map = new Map<string, typeof root>([['', root]]);

  for (const dir of directories) {
    const parts = dir.path.split('/');
    let currentPath = '';
    for (let i = 0; i < parts.length; i++) {
      const part = parts[i];
      const parentPath = currentPath;
      currentPath = currentPath ? `${currentPath}/${part}` : part;
      if (!map.has(currentPath)) {
        const node = { name: part, path: currentPath, children: [] };
        map.set(currentPath, node);
        const parent = map.get(parentPath);
        if (parent) parent.children.push(node);
      }
    }
  }
  return root;
}

function TreeNodeItem({
  node,
  selectedPath,
  onSelect,
  level = 0,
}: {
  node: { name: string; path: string; children: any[] };
  selectedPath: string;
  onSelect: (path: string) => void;
  level?: number;
}) {
  const [expanded, setExpanded] = React.useState(level < 1);
  const hasChildren = node.children.length > 0;
  const isSelected = selectedPath === node.path;
  const isRoot = level === 0;

  return (
    <div>
      <div
        className={`flex items-center gap-2 py-1.5 pr-3 rounded-md cursor-pointer transition-colors ${
          isSelected ? 'bg-[var(--accent-blue)]/10' : 'hover:bg-[var(--background-tertiary)]'
        }`}
        style={{ paddingLeft: `${level * 20 + 12}px` }}
        onClick={() => onSelect(node.path)}
      >
        {hasChildren ? (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              setExpanded(!expanded);
            }}
            className="p-0.5 rounded hover:bg-[var(--background-tertiary)] text-[var(--text-tertiary)]"
          >
            {expanded ? (
              <ChevronDown className="h-3.5 w-3.5" />
            ) : (
              <ChevronRight className="h-3.5 w-3.5" />
            )}
          </button>
        ) : (
          <span className="w-5" />
        )}

        <div className="text-[var(--text-tertiary)]">
          {isSelected ? (
            <CircleDot className="h-4 w-4 text-[var(--accent-blue)]" />
          ) : (
            <Circle className="h-4 w-4" />
          )}
        </div>

        {expanded && hasChildren ? (
          <FolderOpen className="h-4 w-4 text-[var(--accent-blue)]" />
        ) : (
          <Folder className="h-4 w-4 text-[var(--text-tertiary)]" />
        )}

        <span
          className={`text-sm ${
            isSelected ? 'text-[var(--accent-blue)] font-medium' : 'text-[var(--text-primary)]'
          }`}
        >
          {isRoot ? 'Root' : node.name}
          {isRoot && <span className="text-[var(--text-tertiary)] ml-1">(repo root)</span>}
        </span>
      </div>

      {expanded && hasChildren && (
        <div>
          {node.children
            .sort((a: any, b: any) => a.name.localeCompare(b.name))
            .map((child: any) => (
              <TreeNodeItem
                key={child.path}
                node={child}
                selectedPath={selectedPath}
                onSelect={onSelect}
                level={level + 1}
              />
            ))}
        </div>
      )}
    </div>
  );
}

export default function RepoTreeSelector({ appId, repoName, selectedPath, onSelect, onLoadingChange }: RepoTreeSelectorProps) {
  const [directories, setDirectories] = React.useState<TreeNode[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    let cancelled = false;
    onLoadingChange?.(true);
    async function fetchTree() {
      try {
        const res = await fetch(`/api/applications/${appId}/repo-tree`, { credentials: 'include' });
        if (!res.ok) {
          const data = await res.json().catch(() => ({}));
          throw new Error(data.detail || 'Failed to load repository tree');
        }
        const data = await res.json();
        if (!cancelled) {
          setDirectories(data.directories || []);
          setLoading(false);
          onLoadingChange?.(false);
        }
      } catch (e: any) {
        if (!cancelled) {
          setError(e.message);
          setLoading(false);
          onLoadingChange?.(false);
        }
      }
    }
    fetchTree();
    return () => { cancelled = true; };
  }, [appId, onLoadingChange]);

  const tree = React.useMemo(() => buildTree(directories), [directories]);

  if (loading) {
    return (
      <div className="rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] p-4">
        <div className="flex items-center gap-2 text-sm text-[var(--text-tertiary)]">
          <div className="h-4 w-4 animate-spin rounded-full border-2 border-[var(--border-default)] border-t-[var(--accent-blue)]" />
          Loading repository tree...
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)] p-4">
        <p className="text-sm text-[var(--status-error)]">{error}</p>
        <p className="text-xs text-[var(--text-tertiary)] mt-1">
          You can still type a base path manually below.
        </p>
        <input
          type="text"
          placeholder="e.g. frontend/"
          value={selectedPath}
          onChange={(e) => onSelect(e.target.value)}
          className="mt-3 h-9 w-full rounded-md border border-[var(--border-default)] bg-[var(--background-primary)] px-3 text-sm text-[var(--text-primary)]"
        />
      </div>
    );
  }

  return (
    <div className="rounded-lg border border-[var(--border-default)] bg-[var(--background-secondary)]">
      <div className="flex items-center gap-2 px-4 py-3 border-b border-[var(--border-default)]">
        <GitBranch className="h-4 w-4 text-[var(--text-tertiary)]" />
        <span className="text-sm font-medium text-[var(--text-primary)]">{repoName}</span>
        <span className="text-xs text-[var(--text-tertiary)]">Select root directory</span>
      </div>
      <div className="p-2 max-h-80 overflow-y-auto">
        <TreeNodeItem
          node={tree}
          selectedPath={selectedPath}
          onSelect={onSelect}
          level={0}
        />
      </div>
    </div>
  );
}
