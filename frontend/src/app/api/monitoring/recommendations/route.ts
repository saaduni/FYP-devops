import { NextRequest, NextResponse } from 'next/server';

const API_URL = process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

type Category =
  | 'compute'
  | 'database'
  | 'storage'
  | 'caching'
  | 'observability'
  | 'reliability';

function average(values: number[]) {
  if (values.length === 0) return 0;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function getTrend(points: Array<{ value: number }>) {
  if (points.length < 4) return 'stable';
  const split = Math.floor(points.length / 2);
  const older = average(points.slice(0, split).map((point) => point.value));
  const recent = average(points.slice(split).map((point) => point.value));
  if (older === 0 && recent > 0) return 'rising';
  if (older === 0) return 'stable';
  const deltaPct = ((recent - older) / older) * 100;
  if (deltaPct >= 15) return 'rising';
  if (deltaPct <= -15) return 'falling';
  return 'stable';
}

function findSeries(metrics: any, name: string) {
  return Array.isArray(metrics?.series)
    ? (metrics.series.find((entry: any) => entry.name === name)?.dataPoints ?? [])
    : [];
}

function inferAppType(appName: string) {
  const normalized = appName.toLowerCase();
  if (/(shop|store|cart|checkout|product|commerce)/.test(normalized)) return 'commerce';
  if (/(ai|llm|model|agent|inference)/.test(normalized)) return 'ai';
  if (/(api|backend|service)/.test(normalized)) return 'api';
  return 'web';
}

function buildCategoryInsight(category: Category, metrics: any, appName: string) {
  const cpu = Number(metrics?.cpuAvg ?? 0);
  const memory = Number(metrics?.memoryAvg ?? 0);
  const requests = Number(metrics?.requests ?? 0);
  const errorRate = Number(metrics?.errorRate ?? 0);
  const cpuTrend = getTrend(findSeries(metrics, 'CPU Utilization'));
  const memoryTrend = getTrend(findSeries(metrics, 'Memory Utilization'));
  const responseTrend = getTrend(findSeries(metrics, 'Response Time'));
  const requestTrend = getTrend(findSeries(metrics, 'Request Count'));
  const appType = inferAppType(appName);

  const defaults = {
    status: 'healthy',
    summary: 'Current signals look normal for this category.',
    actions: ['Keep current settings'],
  };

  switch (category) {
    case 'compute':
      if (cpu >= 75 || memory >= 80) {
        return {
          status: 'watch',
          summary: `Compute is carrying noticeable load: CPU is ${cpu.toFixed(1)}% and memory is ${memory.toFixed(1)}%, with ${cpuTrend} CPU pressure and ${memoryTrend} memory pressure.`,
          actions: ['Increase CPU', 'Increase memory', 'Raise ECS task count'],
        };
      }
      if (requests > 0 && cpu < 20 && memory < 30) {
        return {
          status: 'underused',
          summary: `Compute looks lightly utilized for the observed traffic. This usually means the service can be right-sized without hurting users.`,
          actions: ['Reduce CPU', 'Reduce memory', 'Lower minimum task count'],
        };
      }
      return {
        status: 'healthy',
        summary: `Compute headroom looks healthy. CPU is ${cpu.toFixed(1)}%, memory is ${memory.toFixed(1)}%, and current trends are not showing saturation.`,
        actions: ['Keep current CPU', 'Keep current memory'],
      };
    case 'database':
      if (errorRate >= 1 || (responseTrend === 'rising' && cpu < 60 && memory < 60)) {
        return {
          status: 'watch',
          summary: 'The app is slowing down or erroring without clear compute saturation, which often points to database or dependency pressure rather than ECS capacity.',
          actions: ['Review DB connections', 'Check query latency', 'Consider a larger DB class'],
        };
      }
      return {
        status: 'stable',
        summary: 'There is no direct database telemetry on this page, but the current runtime signals do not strongly suggest a database bottleneck.',
        actions: ['Keep DB size', 'Continue monitoring latency'],
      };
    case 'storage':
      if (errorRate > 0.5 && requests > 0) {
        return {
          status: 'watch',
          summary: 'Storage is not directly measured here, but elevated errors can also come from exhausted disk, upload failures, or log volume issues during deploys.',
          actions: ['Review disk usage', 'Increase storage if near limit', 'Trim log retention'],
        };
      }
      return {
        status: 'stable',
        summary: 'No storage saturation signal is visible from the current app-level metrics.',
        actions: ['Keep storage settings', 'Move cold data to cheaper storage'],
      };
    case 'caching':
      if (requests > 0 && requestTrend === 'rising' && responseTrend === 'rising') {
        return {
          status: 'opportunity',
          summary: 'Traffic is rising and response time is rising with it. That pattern often benefits from caching before adding more raw compute.',
          actions: ['Add Redis cache', 'Improve CloudFront caching', 'Increase cache TTLs'],
        };
      }
      return {
        status: 'stable',
        summary: 'Caching does not look urgent right now based on the visible traffic and response trends.',
        actions: ['Keep current caching', 'Review cache hit opportunities later'],
      };
    case 'observability':
      if (requests === 0) {
        return {
          status: 'partial',
          summary: 'Observability is only partial right now because traffic is not clearly visible in the metrics window. That lowers confidence for automated recommendations.',
          actions: ['Verify request metric source', 'Add CloudFront or ALB alarms', 'Keep logs open during deploys'],
        };
      }
      return {
        status: 'healthy',
        summary: 'The service is producing enough runtime telemetry for useful monitoring guidance.',
        actions: ['Keep current alarms', 'Add tracing only if debugging gets harder'],
      };
    case 'reliability':
      if (errorRate >= 1) {
        return {
          status: 'risk',
          summary: `Reliability needs attention because the current 5xx rate is ${errorRate.toFixed(2)}%. Users are likely feeling this before capacity changes matter.`,
          actions: ['Review deployment logs', 'Inspect recent releases', 'Tighten health checks'],
        };
      }
      return {
        status: 'healthy',
        summary: appType === 'ai'
          ? 'Reliability looks acceptable for an AI-style workload, with no strong sign of runtime instability in the current window.'
          : 'Reliability looks healthy in the current window, with no strong signal of user-facing instability.',
        actions: ['Keep current reliability settings', 'Continue monitoring error spikes'],
      };
    default:
      return defaults;
  }
}

async function fetchMetrics(token: string, envId: string, timeRange: string) {
  const response = await fetch(
    `${API_URL}/monitoring/environments/${envId}/metrics?timeRange=${encodeURIComponent(timeRange)}`,
    {
      headers: { Authorization: `Bearer ${token}` },
      cache: 'no-store',
    },
  );
  const data = await response.json();
  return { response, data };
}

export async function GET(request: NextRequest) {
  const envId = request.nextUrl.searchParams.get('envId');
  const category = request.nextUrl.searchParams.get('category') as Category | null;
  const timeRange = request.nextUrl.searchParams.get('timeRange') || '24h';
  const appName = request.nextUrl.searchParams.get('appName') || 'application';

  if (!envId) {
    return NextResponse.json({ error: 'envId is required' }, { status: 400 });
  }

  try {
    const token = request.cookies.get('auth_token')?.value;
    if (!token) {
      return NextResponse.json({ error: 'Authentication required' }, { status: 401 });
    }

    const { response, data: metrics } = await fetchMetrics(token, envId, timeRange);
    if (!response.ok) {
      return NextResponse.json(
        { error: metrics?.detail || metrics?.error || 'Failed to fetch recommendations' },
        { status: response.status },
      );
    }

    if (category) {
      const insight = buildCategoryInsight(category, metrics, appName);
      return NextResponse.json({
        category,
        ...insight,
        updatedAt: new Date().toISOString(),
      });
    }

    const recommendations = [];
    if ((metrics.cpuAvg ?? 0) >= 75 || (metrics.memoryAvg ?? 0) >= 75) {
      recommendations.push({
        recommendationId: `rec-${envId}-capacity`,
        type: 'performance_improvement',
        title: 'Review service capacity',
        description: `Average CPU is ${(metrics.cpuAvg ?? 0).toFixed(1)}% and memory is ${(metrics.memoryAvg ?? 0).toFixed(1)}%. Consider increasing task size or autoscaling thresholds.`,
        estimatedImpact: 'Improves headroom during traffic spikes',
        priority: 'high',
      });
    }
    if ((metrics.errorRate ?? 0) > 0.5) {
      recommendations.push({
        recommendationId: `rec-${envId}-errors`,
        type: 'performance_improvement',
        title: 'Investigate elevated 5xx responses',
        description: `The current error rate is ${(metrics.errorRate ?? 0).toFixed(2)}%. Review application logs and recent releases for regressions.`,
        estimatedImpact: 'Reduces user-facing failures',
        priority: 'high',
      });
    }
    if ((metrics.costUsd ?? 0) > 0) {
      recommendations.push({
        recommendationId: `rec-${envId}-cost`,
        type: 'cost_optimization',
        title: 'Track monthly runtime cost',
        description: `Current calculated runtime cost is $${(metrics.costUsd ?? 0).toFixed(2)}. Compare this against expected traffic to right-size the service.`,
        estimatedSavings: 0,
        priority: 'medium',
      });
    }

    return NextResponse.json(recommendations);
  } catch (error) {
    console.error('Error fetching recommendations:', error);
    return NextResponse.json({ error: 'Failed to fetch recommendations' }, { status: 500 });
  }
}
