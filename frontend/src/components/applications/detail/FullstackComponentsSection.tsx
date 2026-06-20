import * as React from 'react';
import Link from 'next/link';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import type { Application, ApplicationComponentSummary } from '@/types';
import {
  normalizeStatus,
  statusBadgeStyle,
  statusLabel,
} from '@/types';
import {
  ArrowRight,
  ExternalLink,
  Layers,
  Server,
  Globe,
  Package,
} from 'lucide-react';

/**
 * Renders the per-component drill-in rows for a fullstack application.
 *
 * Intentionally styled as a flat list of rows (AWS-console-like) rather
 * than a grid of cards: users scanning a fullstack app want to see
 * "frontend → url" and "backend → url" at a glance, with the same row
 * affordances for each.
 *
 * Hidden entirely for non-fullstack apps so the detail page stays clean
 * for single-component applications.
 */
export interface FullstackComponentsSectionProps {
  application: Application;
}

export function FullstackComponentsSection({
  application,
}: FullstackComponentsSectionProps) {
  const components = application.components;
  if (!application.isFullstack || !components || components.length === 0) {
    return null;
  }

  return (
    <Card padding="none" className="overflow-hidden">
      <div className="px-4 py-3 border-b border-[var(--border-default)] bg-[var(--background-tertiary)] flex items-center gap-2">
        <Layers className="h-4 w-4 text-[var(--text-secondary)]" />
        <h2 className="text-sm font-semibold text-[var(--text-primary)]">
          Components
        </h2>
        <Badge variant="info" className="text-[10px]">
          {components.length}
        </Badge>
      </div>

      <ul className="divide-y divide-[var(--border-default)]">
        {components.map((c) => (
          <li key={c.componentAppId}>
            <ComponentRow component={c} />
          </li>
        ))}
      </ul>
    </Card>
  );
}

function ComponentRow({ component }: { component: ApplicationComponentSummary }) {
  const status = component.status
    ? normalizeStatus(component.status)
    : null;
  const badge = status ? statusBadgeStyle(status) : null;

  return (
    <Link
      href={`/applications/${component.componentAppId}`}
      className="group flex items-center gap-4 px-4 py-3 hover:bg-[var(--background-hover)] transition-colors"
    >
      <ComponentTypeIcon type={component.componentType} />

      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-medium text-[var(--text-primary)] truncate">
            {component.name || component.componentId || 'Component'}
          </h3>
          {component.componentType && (
            <Badge variant="neutral" className="text-[10px] capitalize">
              {component.componentType}
            </Badge>
          )}
          {badge && status && (
            <Badge variant={badge.variant} dot={badge.live} className="text-[10px]">
              {statusLabel(status)}
            </Badge>
          )}
        </div>
        {component.componentPath && (
          <p className="text-xs text-[var(--text-tertiary)] font-mono truncate mt-0.5">
            {component.componentPath}
          </p>
        )}
      </div>

      {component.url ? (
        <a
          href={component.url}
          target="_blank"
          rel="noopener noreferrer"
          onClick={(e) => e.stopPropagation()}
          className="hidden md:inline-flex items-center gap-1 text-xs text-[var(--accent-blue)] hover:underline truncate max-w-[260px]"
        >
          <ExternalLink className="h-3 w-3 flex-shrink-0" />
          <span className="truncate">{component.url.replace(/^https?:\/\//, '')}</span>
        </a>
      ) : (
        <span className="hidden md:inline-block text-xs text-[var(--text-tertiary)]">
          No URL yet
        </span>
      )}

      <ArrowRight className="h-4 w-4 text-[var(--text-tertiary)] group-hover:text-[var(--text-primary)] flex-shrink-0 transition-colors" />
    </Link>
  );
}

function ComponentTypeIcon({ type }: { type: string | null }) {
  const Icon =
    type === 'frontend' ? Globe : type === 'backend' ? Server : Package;
  return (
    <div className="w-9 h-9 rounded-md bg-[var(--background-tertiary)] flex items-center justify-center flex-shrink-0">
      <Icon className="h-4 w-4 text-[var(--text-secondary)]" />
    </div>
  );
}
