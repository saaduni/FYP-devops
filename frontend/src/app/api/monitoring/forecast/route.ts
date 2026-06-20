import { NextRequest, NextResponse } from 'next/server';

const API_URL = process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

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

export async function GET(request: NextRequest) {
  const envId = request.nextUrl.searchParams.get('envId');
  const appName = request.nextUrl.searchParams.get('appName') || 'application';
  const horizonDays = Number(request.nextUrl.searchParams.get('horizonDays') || '30');

  if (!envId) {
    return NextResponse.json({ error: 'envId is required' }, { status: 400 });
  }

  try {
    const token = request.cookies.get('auth_token')?.value;
    if (!token) {
      return NextResponse.json({ error: 'Authentication required' }, { status: 401 });
    }

    const metricsResponse = await fetch(
      `${API_URL}/monitoring/environments/${envId}/metrics?timeRange=7d`,
      {
        headers: { Authorization: `Bearer ${token}` },
        cache: 'no-store',
      },
    );
    const metrics = await metricsResponse.json();
    if (!metricsResponse.ok) {
      return NextResponse.json(
        { error: metrics?.detail || metrics?.error || 'Failed to fetch forecast' },
        { status: metricsResponse.status },
      );
    }

    const requests = Number(metrics.requests ?? 0);
    const cpu = Number(metrics.cpuAvg ?? 0);
    const memory = Number(metrics.memoryAvg ?? 0);
    const cpuTrend = getTrend(findSeries(metrics, 'CPU Utilization'));
    const requestTrend = getTrend(findSeries(metrics, 'Request Count'));
    const responseTrend = getTrend(findSeries(metrics, 'Response Time'));
    const appType = inferAppType(appName);
    const now = new Date();
    const currentMonth = now.getUTCMonth() + 1;
    const commerceSeason =
      appType === 'commerce'
        ? currentMonth >= 9
          ? 'Peak retail season is approaching later in the year, so keep extra headroom in mind for promotional traffic.'
          : 'No major retail spike is expected in the immediate forecast window.'
        : 'No retail-event uplift is applied because this app does not look like a commerce workload.';

    const projectedTraffic = requestTrend === 'rising'
      ? 'Traffic is likely to climb modestly if the current pattern continues.'
      : requestTrend === 'falling'
      ? 'Traffic is likely to stay flat or soften slightly from the recent baseline.'
      : 'Traffic is likely to remain close to the current baseline in the near term.';

    const projectedCpu = cpuTrend === 'rising'
      ? `CPU load may move above ${Math.min(95, Math.round(cpu * 1.2 + 5))}% during the next busy window if nothing changes.`
      : `CPU load is more likely to stay near the current ${cpu.toFixed(1)}% average.`;

    const projectedMemory = memory >= 70
      ? `Memory is already elevated at ${memory.toFixed(1)}%, so even moderate traffic growth could tighten headroom.`
      : `Memory has room at ${memory.toFixed(1)}%, which lowers short-term scaling urgency.`;

    const headline =
      appType === 'ai'
        ? 'Forecast leans on observed runtime trends rather than shopping-season assumptions.'
        : appType === 'commerce'
        ? 'Forecast blends observed runtime trends with commerce-season awareness.'
        : 'Forecast is based on observed runtime trends and current workload shape.';

    return NextResponse.json({
      headline,
      bullets: [
        projectedTraffic,
        projectedCpu,
        projectedMemory,
        responseTrend === 'rising'
          ? 'Response time is also rising, so performance may degrade before the service fully saturates.'
          : 'Response time is not showing a strong worsening trend right now.',
        commerceSeason,
      ],
      actions: cpu >= 75 || memory >= 80
        ? ['Prepare a larger task size', 'Raise autoscaling limits', 'Review cache opportunities']
        : ['Keep current capacity', 'Watch request growth weekly', 'Re-run forecast before major releases'],
      horizonDays,
      updatedAt: new Date().toISOString(),
      requestBaseline: requests,
      cpuBaseline: cpu,
      memoryBaseline: memory,
    });
  } catch (error) {
    console.error('Error building forecast:', error);
    return NextResponse.json({ error: 'Failed to build forecast' }, { status: 500 });
  }
}
