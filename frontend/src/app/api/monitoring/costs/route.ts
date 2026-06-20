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
      `${API_URL}/monitoring/environments/${envId}/metrics?timeRange=24h`,
      {
        headers: { Authorization: `Bearer ${token}` },
        cache: 'no-store',
      }
    );
    const metrics = await metricsResponse.json();
    if (!metricsResponse.ok) {
      return NextResponse.json(
        { error: metrics?.detail || metrics?.error || 'Failed to fetch costs' },
        { status: metricsResponse.status }
      );
    }

    // Use the actual cost from CloudWatch/Cost Explorer
    const currentMonth = metrics.costUsd ?? 0;

    // Build a real breakdown if backend provides it, otherwise single entry
    const breakdown = metrics.costBreakdown && Array.isArray(metrics.costBreakdown)
      ? metrics.costBreakdown
      : currentMonth > 0
        ? [{ service: 'Compute (ECS/EC2)', amount: currentMonth, percentage: 100 }]
        : [];

    return NextResponse.json({
      tenantId: 'current-user',
      currentMonth,
      previousMonth: metrics.previousMonthCost ?? currentMonth,
      trend: metrics.costTrend ?? 0,
      breakdown,
    });
  } catch (error) {
    console.error('Error fetching costs:', error);
    return NextResponse.json({ error: 'Failed to fetch costs' }, { status: 500 });
  }
}
