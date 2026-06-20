'use client';

import * as React from 'react';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { 
  Lightbulb, 
  DollarSign, 
  Zap, 
  Shield, 
  ChevronRight,
  Sparkles,
  AlertCircle,
  CheckCircle2
} from 'lucide-react';
import type { AIRecommendation } from '@/types';

interface AIRecommendationsPanelProps {
  envId: string;
}

const typeConfig: Record<
  AIRecommendation['type'],
  { icon: React.ReactNode; color: string; label: string }
> = {
  cost_optimization: {
    icon: <DollarSign className="h-4 w-4" />,
    color: 'var(--status-success)',
    label: 'Cost Optimization',
  },
  performance_improvement: {
    icon: <Zap className="h-4 w-4" />,
    color: 'var(--status-info)',
    label: 'Performance',
  },
  security_enhancement: {
    icon: <Shield className="h-4 w-4" />,
    color: 'var(--status-warning)',
    label: 'Security',
  },
};

const priorityConfig: Record<
  AIRecommendation['priority'],
  { variant: 'success' | 'warning' | 'error'; label: string }
> = {
  low: { variant: 'success', label: 'Low' },
  medium: { variant: 'warning', label: 'Medium' },
  high: { variant: 'error', label: 'High' },
};

/**
 * AI recommendations panel for monitoring dashboard.
 * Displays AI-generated optimization suggestions.
 * Requirements: 9.5, 9.6
 */
export function AIRecommendationsPanel({ envId }: AIRecommendationsPanelProps) {
  const [recommendations, setRecommendations] = React.useState<AIRecommendation[]>([]);
  const [isLoading, setIsLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [appliedIds, setAppliedIds] = React.useState<Set<string>>(new Set());
  const [applyingId, setApplyingId] = React.useState<string | null>(null);

  React.useEffect(() => {
    async function fetchRecommendations() {
      setIsLoading(true);
      setError(null);
      
      try {
        const res = await fetch(`/api/monitoring/recommendations?envId=${envId}`);
        
        if (!res.ok) {
          throw new Error('Failed to fetch recommendations');
        }
        
        const data = await res.json();
        setRecommendations(data);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load recommendations');
      } finally {
        setIsLoading(false);
      }
    }

    fetchRecommendations();
  }, [envId]);

  const handleApply = async (recommendationId: string) => {
    setApplyingId(recommendationId);
    
    // Simulate applying the recommendation
    await new Promise(resolve => setTimeout(resolve, 1500));
    
    setAppliedIds(prev => new Set([...prev, recommendationId]));
    setApplyingId(null);
  };

  // Sort by priority (high first)
  const sortedRecommendations = [...recommendations].sort((a, b) => {
    const priorityOrder = { high: 0, medium: 1, low: 2 };
    return priorityOrder[a.priority] - priorityOrder[b.priority];
  });

  const totalSavings = recommendations
    .filter(r => r.estimatedSavings)
    .reduce((sum, r) => sum + (r.estimatedSavings || 0), 0);

  if (isLoading) {
    return (
      <Card padding="md" className="animate-pulse">
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div className="h-6 w-40 bg-[var(--background-tertiary)] rounded" />
            <div className="h-6 w-24 bg-[var(--background-tertiary)] rounded" />
          </div>
          {[...Array(2)].map((_, i) => (
            <div key={i} className="h-24 bg-[var(--background-tertiary)] rounded-lg" />
          ))}
        </div>
      </Card>
    );
  }

  if (error) {
    return (
      <Card padding="md">
        <div className="flex flex-col items-center justify-center py-8 gap-3">
          <AlertCircle className="h-8 w-8 text-[var(--status-error)]" />
          <p className="text-sm text-[var(--text-secondary)]">{error}</p>
        </div>
      </Card>
    );
  }

  return (
    <Card padding="md">
      <div className="space-y-4">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div className="flex items-center gap-2">
            <div className="p-1.5 rounded-md bg-[var(--accent-blue)]20">
              <Sparkles className="h-4 w-4 text-[var(--accent-blue)]" />
            </div>
            <h3 className="text-lg font-medium text-[var(--text-primary)]">
              AI Recommendations
            </h3>
          </div>
          <div className="flex items-center gap-2">
            {totalSavings > 0 && (
              <Badge variant="success" className="gap-1">
                <DollarSign className="h-3 w-3" />
                Potential savings: ${totalSavings.toFixed(0)}/mo
              </Badge>
            )}
            <Badge variant="info">
              {recommendations.length} suggestion{recommendations.length !== 1 ? 's' : ''}
            </Badge>
          </div>
        </div>

        {sortedRecommendations.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-8 text-center">
            <div className="p-3 rounded-full bg-[var(--status-success-bg)] mb-3">
              <CheckCircle2 className="h-6 w-6 text-[var(--status-success)]" />
            </div>
            <p className="text-sm text-[var(--text-secondary)]">
              No recommendations at this time.
            </p>
            <p className="text-xs text-[var(--text-tertiary)] mt-1">
              Your infrastructure looks optimized!
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {sortedRecommendations.map(rec => {
              const config = typeConfig[rec.type];
              const priority = priorityConfig[rec.priority];
              const isApplied = appliedIds.has(rec.recommendationId);
              const isApplying = applyingId === rec.recommendationId;

              return (
                <div
                  key={rec.recommendationId}
                  className={`p-4 bg-[var(--background-tertiary)] rounded-lg transition-opacity ${
                    isApplied ? 'opacity-60' : ''
                  }`}
                >
                  <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                    <div className="flex-1 min-w-0 space-y-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <div
                          className="p-1 rounded"
                          style={{ backgroundColor: `${config.color}20` }}
                        >
                          <span style={{ color: config.color }}>{config.icon}</span>
                        </div>
                        <Badge variant={priority.variant}>
                          {priority.label} Priority
                        </Badge>
                        <h4 className="font-medium text-[var(--text-primary)]">
                          {rec.title}
                        </h4>
                      </div>
                      <p className="text-sm text-[var(--text-secondary)]">
                        {rec.description}
                      </p>
                      <div className="flex flex-wrap items-center gap-3 text-sm">
                        {rec.estimatedSavings && (
                          <span className="text-[var(--status-success)] font-medium">
                            Save ~${rec.estimatedSavings}/month
                          </span>
                        )}
                        {rec.estimatedImpact && (
                          <span className="text-[var(--status-info)] font-medium">
                            {rec.estimatedImpact}
                          </span>
                        )}
                      </div>
                    </div>
                    <Button
                      variant={isApplied ? 'ghost' : 'secondary'}
                      size="sm"
                      onClick={() => handleApply(rec.recommendationId)}
                      disabled={isApplied || isApplying}
                      className="gap-1 flex-shrink-0"
                    >
                      {isApplied ? (
                        <>
                          <CheckCircle2 className="h-4 w-4" />
                          Applied
                        </>
                      ) : isApplying ? (
                        <>
                          <span className="h-4 w-4 border-2 border-current border-t-transparent rounded-full animate-spin" />
                          Applying...
                        </>
                      ) : (
                        <>
                          Apply
                          <ChevronRight className="h-4 w-4" />
                        </>
                      )}
                    </Button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </Card>
  );
}

AIRecommendationsPanel.displayName = 'AIRecommendationsPanel';
