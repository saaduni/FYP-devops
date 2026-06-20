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
        { error: metrics?.detail || metrics?.error || 'Failed to fetch incidents' },
        { status: metricsResponse.status }
      );
    }

    const incidents = [];
    const now = new Date().toISOString();
    if ((metrics.errorRate ?? 0) >= 1) {
      incidents.push({
        incidentId: `incident-${envId}-errors`,
        envId,
        title: 'Elevated error rate detected',
        description: `The application is serving ${(metrics.errorRate ?? 0).toFixed(2)}% errors in the selected window.`,
        severity: (metrics.errorRate ?? 0) >= 5 ? 'critical' : 'high',
        status: 'open',
        createdAt: now,
      });
    }
    if ((metrics.cpuAvg ?? 0) >= 90 || (metrics.memoryAvg ?? 0) >= 90) {
      incidents.push({
        incidentId: `incident-${envId}-capacity`,
        envId,
        title: 'Capacity pressure detected',
        description: `CPU is ${(metrics.cpuAvg ?? 0).toFixed(1)}% and memory is ${(metrics.memoryAvg ?? 0).toFixed(1)}%.`,
        severity: 'medium',
        status: 'investigating',
        createdAt: now,
      });
    }

    return NextResponse.json(incidents);
  } catch (error) {
    console.error('Error fetching incidents:', error);
    return NextResponse.json({ error: 'Failed to fetch incidents' }, { status: 500 });
  }
}
