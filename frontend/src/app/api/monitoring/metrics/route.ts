import { NextRequest, NextResponse } from 'next/server';
import type { TimeRange } from '@/types';

const API_URL = process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

export async function GET(request: NextRequest) {
  const searchParams = request.nextUrl.searchParams;
  const envId = searchParams.get('envId');
  const timeRange = (searchParams.get('timeRange') || '24h') as TimeRange;

  if (!envId) {
    return NextResponse.json({ error: 'envId is required' }, { status: 400 });
  }

  try {
    const token = request.cookies.get('auth_token')?.value;
    if (!token) {
      return NextResponse.json({ error: 'Authentication required' }, { status: 401 });
    }

    const response = await fetch(
      `${API_URL}/monitoring/environments/${envId}/metrics?timeRange=${encodeURIComponent(timeRange)}`,
      {
        headers: { Authorization: `Bearer ${token}` },
        cache: 'no-store',
      }
    );

    const data = await response.json();
    if (!response.ok) {
      return NextResponse.json(
        { error: data?.detail || data?.error || 'Failed to fetch metrics' },
        { status: response.status }
      );
    }

    return NextResponse.json({
      summary: {
        envId: data.envId,
        periodStart: data.periodStart,
        periodEnd: data.periodEnd,
        cpuAvg: data.cpuAvg ?? 0,
        cpuP95: data.cpuP95 ?? 0,
        memoryAvg: data.memoryAvg ?? 0,
        requests: data.requests ?? 0,
        errorRate: data.errorRate ?? 0,
        costUsd: data.costUsd ?? 0,
      },
      metricSources: data.metricSources || {
        requestCount: 'none',
        errorRate: 'none',
        responseTime: 'none',
      },
      series: Array.isArray(data.series) ? data.series : [],
    });
  } catch (error) {
    console.error('Error fetching metrics:', error);
    return NextResponse.json({ error: 'Failed to fetch metrics' }, { status: 500 });
  }
}
