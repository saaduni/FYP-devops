import { NextRequest, NextResponse } from 'next/server';

const API_URL = process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

export async function GET(request: NextRequest) {
  const envId = request.nextUrl.searchParams.get('envId');
  if (!envId) {
    return NextResponse.json({ error: 'envId is required' }, { status: 400 });
  }

  try {
    const token = request.cookies.get('auth_token')?.value;
    if (!token) {
      return NextResponse.json({ error: 'Authentication required' }, { status: 401 });
    }

    const metricsResponse = await fetch(
      `${API_URL}/monitoring/environments/${envId}/metrics?timeRange=1h`,
      {
        headers: { Authorization: `Bearer ${token}` },
        cache: 'no-store',
      }
    );
    const metrics = await metricsResponse.json();
    if (!metricsResponse.ok) {
      return NextResponse.json(
        { error: metrics?.detail || metrics?.error || 'Failed to fetch health status' },
        { status: metricsResponse.status }
      );
    }

    const now = new Date().toISOString();
    const errorRate = metrics.errorRate ?? 0;
    const cpuAvg = metrics.cpuAvg ?? 0;
    const memoryAvg = metrics.memoryAvg ?? 0;
    const requestCount = metrics.requests ?? 0;

    const applicationStatus =
      errorRate >= 5 ? 'down' : errorRate >= 1 ? 'degraded' : 'healthy';
    const computeStatus =
      cpuAvg >= 90 || memoryAvg >= 90 ? 'degraded' : 'healthy';
    const trafficStatus =
      requestCount === 0 ? 'degraded' : 'healthy';

    return NextResponse.json([
      { name: 'Application', status: applicationStatus, lastChecked: now },
      { name: 'Compute Service', status: computeStatus, lastChecked: now },
      { name: 'Traffic Flow', status: trafficStatus, lastChecked: now },
    ]);
  } catch (error) {
    console.error('Error fetching health:', error);
    return NextResponse.json({ error: 'Failed to fetch health status' }, { status: 500 });
  }
}
