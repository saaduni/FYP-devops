import { NextRequest, NextResponse } from 'next/server';

const API_URL = process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

export async function GET(request: NextRequest) {
  try {
    const token = request.cookies.get('auth_token')?.value;
    if (!token) {
      return NextResponse.json({ error: 'Authentication required' }, { status: 401 });
    }

    const search = request.nextUrl.searchParams.toString();
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 15000);
    const response = await fetch(`${API_URL}/billing/history${search ? `?${search}` : ''}`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: 'no-store',
      signal: controller.signal,
    });
    clearTimeout(timeoutId);

    const data = await response.json();
    if (!response.ok) {
      return NextResponse.json(
        { error: data?.detail || data?.error || 'Failed to fetch billing history' },
        { status: response.status },
      );
    }

    return NextResponse.json(data);
  } catch (error) {
    if ((error as Error)?.name !== 'AbortError') {
      console.error('Error fetching billing history:', error);
    }
    return NextResponse.json({ months: [] });
  }
}
