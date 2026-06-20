'use client';

import * as React from 'react';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Sparkles, TrendingUp, Activity, AlertTriangle, Cpu, HardDrive } from 'lucide-react';
import type { MetricSeries } from '@/types';

interface MonitoringAIOpsBriefProps {
  cpuAvg: number;
  memoryAvg: number;
  errorRate: number;
  requests: number;
  costUsd: number;
  series: MetricSeries[];
}

function average(values: number[]) {
  if (values.length === 0) return 0;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function slopeLabel(points: { value: number }[]) {
  if (points.length < 4) return 'stable';
  const mid = Math.floor(points.length / 2);
  const older = average(points.slice(0, mid).map((point) => point.value));
  const recent = average(points.slice(mid).map((point) => point.value));
  if (older === 0 && recent > 0) return 'rising';
  if (older === 0) return 'stable';
  const change = ((recent - older) / older) * 100;
  if (change > 15) return 'rising';
  if (change < -15) return 'falling';
  return 'stable';
}

function findSeries(series: MetricSeries[], name: string) {
  return series.find((entry) => entry.name === name)?.dataPoints ?? [];
}

export function MonitoringAIOpsBrief({
  cpuAvg,
  memoryAvg,
  errorRate,
  requests,
  costUsd,
  series,
}: MonitoringAIOpsBriefProps) {
  const cpuTrend = slopeLabel(findSeries(series, 'CPU Utilization'));
  const memoryTrend = slopeLabel(findSeries(series, 'Memory Utilization'));
  const requestTrend = slopeLabel(findSeries(series, 'Request Count'));
  const responseTrend = slopeLabel(findSeries(series, 'Response Time'));

  const capacityRisk = cpuAvg >= 80 || memoryAvg >= 80;
  const userImpact = errorRate >= 1;
  const underutilized = requests < 100 && cpuAvg < 25 && memoryAvg < 35;

  const headline = capacityRisk
    ? 'Capacity pressure is building.'
    : userImpact
      ? 'Users may be feeling errors.'
      : underutilized
        ? 'The service looks lightly utilized.'
        : 'The service looks operationally healthy.';

  const summary = capacityRisk
    ? `CPU is averaging ${cpuAvg.toFixed(1)}% and memory ${memoryAvg.toFixed(1)}%. ${cpuTrend === 'rising' || memoryTrend === 'rising' ? 'Both trends are climbing, so scale-up planning is justified.' : 'Headroom is narrow, even without a strong upward trend.'}`
    : userImpact
      ? `Error rate is ${errorRate.toFixed(2)}%. Response time is ${responseTrend}, so this points to an application or dependency issue more than raw saturation.`
      : underutilized
        ? `Traffic is low at ${requests.toLocaleString()} requests for the window, with CPU ${cpuAvg.toFixed(1)}% and memory ${memoryAvg.toFixed(1)}%. This looks like a good candidate for right-sizing if costs matter.`
        : `CPU is ${cpuAvg.toFixed(1)}%, memory is ${memoryAvg.toFixed(1)}%, request volume is ${requestTrend}, and response time is ${responseTrend}. Nothing in the current window suggests urgent scaling action.`;

  const recommendations = [
    capacityRisk
      ? 'Add CPU/memory or increase autoscaling limits before the next traffic spike.'
      : 'Keep current capacity; no immediate scale-up signal is visible.',
    userImpact
      ? 'Prioritize application logs and recent changes before adding infra.'
      : 'Use logs and error trends to confirm whether issues are infra-driven or code-driven.',
    costUsd > 0 && underutilized
      ? `Current estimated monthly cost is $${costUsd.toFixed(2)}. If this traffic pattern is typical, a smaller task size is worth testing.`
      : 'Continue watching request count and response time together so scaling decisions are based on user load, not CPU alone.',
  ];

  return (
    <Card padding="lg" className="overflow-hidden border-[var(--accent-blue)]/20 bg-[linear-gradient(135deg,rgba(59,130,246,0.08),rgba(16,185,129,0.05))]">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <div className="rounded-md bg-[var(--accent-blue)]/15 p-2 text-[var(--accent-blue)]">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <p className="text-sm font-medium text-[var(--text-primary)]">AI Ops Brief</p>
              <p className="text-xs text-[var(--text-tertiary)]">Automated interpretation of the current monitoring window</p>
            </div>
          </div>
          <div>
            <h3 className="text-xl font-semibold text-[var(--text-primary)]">{headline}</h3>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">{summary}</p>
          </div>
        </div>

        <div className="flex flex-wrap gap-2 lg:max-w-sm lg:justify-end">
          <Badge variant={capacityRisk ? 'warning' : 'success'} className="gap-1">
            <Cpu className="h-3 w-3" />
            CPU {cpuTrend}
          </Badge>
          <Badge variant={capacityRisk ? 'warning' : 'success'} className="gap-1">
            <HardDrive className="h-3 w-3" />
            Memory {memoryTrend}
          </Badge>
          <Badge variant={userImpact ? 'error' : 'info'} className="gap-1">
            <AlertTriangle className="h-3 w-3" />
            Error rate {errorRate.toFixed(2)}%
          </Badge>
          <Badge variant="info" className="gap-1">
            <Activity className="h-3 w-3" />
            {requests.toLocaleString()} requests
          </Badge>
          <Badge variant="neutral" className="gap-1">
            <TrendingUp className="h-3 w-3" />
            Response {responseTrend}
          </Badge>
        </div>
      </div>

      <div className="mt-5 grid gap-3 lg:grid-cols-3">
        {recommendations.map((item) => (
          <div
            key={item}
            className="rounded-xl border border-[var(--border-default)]/80 bg-[var(--background-secondary)]/85 p-4 text-sm text-[var(--text-secondary)]"
          >
            {item}
          </div>
        ))}
      </div>
    </Card>
  );
}

MonitoringAIOpsBrief.displayName = 'MonitoringAIOpsBrief';
