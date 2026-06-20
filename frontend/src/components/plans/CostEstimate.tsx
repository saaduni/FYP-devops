'use client';

import * as React from 'react';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { DollarSign, TrendingUp, TrendingDown, AlertTriangle } from 'lucide-react';
import type { CostBreakdownItem, TierCheckStatus } from '@/types';

interface CostEstimateProps {
  costEstimateUsd: number;
  costBreakdown: CostBreakdownItem[];
  tierCheckStatus: TierCheckStatus;
  currentCost?: number;
}

/**
 * Format currency value
 */
function formatCurrency(amount: number): string {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(amount);
}

/**
 * Get service color for breakdown chart
 */
function getServiceColor(service: string): string {
  const colors: Record<string, string> = {
    ec2: '#FF9900', // AWS Orange
    rds: '#3B48CC', // AWS Blue
    s3: '#569A31', // AWS Green
    lambda: '#FF9900',
    vpc: '#8C4FFF', // Purple
    elb: '#FF4F8B', // Pink
    cloudfront: '#8C4FFF',
    default: '#71717a',
  };
  return colors[service.toLowerCase()] || colors.default;
}

/**
 * CostEstimate Component
 * Displays monthly cost with breakdown by service and comparison with current cost
 * Requirements: 6.2
 */
export function CostEstimate({
  costEstimateUsd,
  costBreakdown,
  tierCheckStatus,
  currentCost,
}: CostEstimateProps) {
  // Calculate total from breakdown for percentage calculation
  const totalFromBreakdown = costBreakdown.reduce((sum, item) => sum + item.amount, 0);
  
  // Calculate cost difference if current cost is provided
  const costDifference = currentCost !== undefined ? costEstimateUsd - currentCost : null;
  const percentageChange = currentCost && currentCost > 0 
    ? ((costDifference || 0) / currentCost) * 100 
    : null;

  return (
    <Card padding="none" className="overflow-hidden">
      {/* Header */}
      <div className="px-4 py-3 border-b border-[var(--border-default)] bg-[var(--background-tertiary)]">
        <h3 className="text-sm font-medium text-[var(--text-primary)]">
          Cost Estimate
        </h3>
      </div>

      {/* Content */}
      <div className="p-4 space-y-4">
        {/* Monthly Cost */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <DollarSign className="h-5 w-5 text-[var(--status-success)]" />
            <span className="text-sm text-[var(--text-secondary)]">Monthly</span>
          </div>
          <span className="text-2xl font-semibold text-[var(--text-primary)]">
            {formatCurrency(costEstimateUsd)}
          </span>
        </div>

        {/* Cost Comparison */}
        {costDifference !== null && (
          <div className="flex items-center justify-between p-3 rounded-lg bg-[var(--background-tertiary)]">
            <span className="text-sm text-[var(--text-secondary)]">
              vs. Current
            </span>
            <div className="flex items-center gap-2">
              {costDifference > 0 ? (
                <>
                  <TrendingUp className="h-4 w-4 text-[var(--status-error)]" />
                  <span className="text-sm font-medium text-[var(--status-error)]">
                    +{formatCurrency(costDifference)}
                  </span>
                </>
              ) : costDifference < 0 ? (
                <>
                  <TrendingDown className="h-4 w-4 text-[var(--status-success)]" />
                  <span className="text-sm font-medium text-[var(--status-success)]">
                    {formatCurrency(costDifference)}
                  </span>
                </>
              ) : (
                <span className="text-sm text-[var(--text-secondary)]">
                  No change
                </span>
              )}
              {percentageChange !== null && Math.abs(percentageChange) > 0.01 && (
                <span className="text-xs text-[var(--text-tertiary)]">
                  ({percentageChange > 0 ? '+' : ''}{percentageChange.toFixed(1)}%)
                </span>
              )}
            </div>
          </div>
        )}

        {/* Tier Check Status */}
        {tierCheckStatus === 'exceeds_limits' && (
          <div className="flex items-start gap-2 p-3 rounded-lg bg-[var(--status-warning)]/10 border border-[var(--status-warning)]/20">
            <AlertTriangle className="h-4 w-4 text-[var(--status-warning)] mt-0.5 flex-shrink-0" />
            <div>
              <p className="text-sm font-medium text-[var(--status-warning)]">
                Exceeds Tier Limits
              </p>
              <p className="text-xs text-[var(--text-secondary)] mt-1">
                This plan exceeds your subscription tier limits. Consider upgrading or adjusting resources.
              </p>
            </div>
          </div>
        )}

        {/* Cost Breakdown */}
        {costBreakdown.length > 0 && (
          <div className="space-y-3">
            <h4 className="text-xs font-medium text-[var(--text-tertiary)] uppercase tracking-wider">
              Breakdown by Service
            </h4>
            
            {/* Visual bar chart */}
            <div className="h-3 rounded-full overflow-hidden bg-[var(--background-tertiary)] flex">
              {costBreakdown.map((item, index) => {
                const percentage = totalFromBreakdown > 0 
                  ? (item.amount / totalFromBreakdown) * 100 
                  : 0;
                return (
                  <div
                    key={index}
                    className="h-full transition-all duration-300"
                    style={{
                      width: `${percentage}%`,
                      backgroundColor: getServiceColor(item.service),
                    }}
                    title={`${item.service}: ${formatCurrency(item.amount)}`}
                  />
                );
              })}
            </div>

            {/* Service list */}
            <div className="space-y-2">
              {costBreakdown.map((item, index) => {
                const percentage = totalFromBreakdown > 0 
                  ? (item.amount / totalFromBreakdown) * 100 
                  : 0;
                return (
                  <div
                    key={index}
                    className="flex items-center justify-between text-sm"
                  >
                    <div className="flex items-center gap-2">
                      <span
                        className="w-3 h-3 rounded-full"
                        style={{ backgroundColor: getServiceColor(item.service) }}
                      />
                      <span className="text-[var(--text-secondary)] capitalize">
                        {item.service}
                      </span>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="text-[var(--text-tertiary)] text-xs">
                        {percentage.toFixed(1)}%
                      </span>
                      <span className="text-[var(--text-primary)] font-medium tabular-nums">
                        {formatCurrency(item.amount)}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Empty state */}
        {costBreakdown.length === 0 && (
          <div className="text-center py-4">
            <p className="text-sm text-[var(--text-tertiary)]">
              No cost breakdown available
            </p>
          </div>
        )}
      </div>
    </Card>
  );
}

CostEstimate.displayName = 'CostEstimate';
