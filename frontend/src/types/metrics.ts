/**
 * Metrics-related type definitions
 * Matches backend API responses for monitoring and metrics
 */

export interface MetricsSummary {
  envId: string;
  periodStart: string;
  periodEnd: string;
  cpuAvg: number;
  cpuP95: number;
  memoryAvg: number;
  requests: number;
  errorRate: number;
  costUsd: number;
}

export interface MetricDataPoint {
  timestamp: string;
  value: number;
}

export interface MetricSeries {
  name: string;
  unit: string;
  dataPoints: MetricDataPoint[];
}

export type TimeRange = '1h' | '6h' | '24h' | '7d' | '30d';

export interface CostSummary {
  tenantId: string;
  currentMonth: number;
  previousMonth: number;
  trend: number;
  breakdown: CostBreakdownByService[];
}

export interface CostBreakdownByService {
  service: string;
  amount: number;
  percentage: number;
}

export type ServiceHealthStatus = 'healthy' | 'degraded' | 'down';

export interface ServiceHealth {
  name: string;
  status: ServiceHealthStatus;
  lastChecked: string;
}

export interface Incident {
  incidentId: string;
  envId: string;
  title: string;
  description: string;
  severity: 'low' | 'medium' | 'high' | 'critical';
  status: 'open' | 'investigating' | 'resolved';
  createdAt: string;
  resolvedAt?: string;
}

export interface AIRecommendation {
  recommendationId: string;
  type: 'cost_optimization' | 'performance_improvement' | 'security_enhancement';
  title: string;
  description: string;
  estimatedSavings?: number;
  estimatedImpact?: string;
  priority: 'low' | 'medium' | 'high';
}
