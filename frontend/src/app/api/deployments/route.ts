import { NextRequest, NextResponse } from 'next/server';

const API_URL = process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

export async function GET(request: NextRequest) {
  const token = request.cookies.get('auth_token')?.value;
  if (!token) {
    return NextResponse.json({ error: 'Authentication required' }, { status: 401 });
  }

  const search = request.nextUrl.searchParams.toString();
  const backendUrl = `${API_URL}/deployments${search ? `?${search}` : ''}`;

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 10000);

  try {
    const response = await fetch(backendUrl, {
      headers: { Authorization: `Bearer ${token}` },
      cache: 'no-store',
      signal: controller.signal,
    });
    clearTimeout(timeoutId);

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      return NextResponse.json(
        { error: data?.detail || data?.error || 'Failed to fetch deployments' },
        { status: response.status },
      );
    }
    return NextResponse.json(data);
  } catch (error) {
    clearTimeout(timeoutId);
    if ((error as Error)?.name !== 'AbortError') {
      console.error('Error fetching deployments:', error);
    }
    return NextResponse.json({ error: 'Deployment service unavailable' }, { status: 503 });
  }
}

export async function POST(request: NextRequest) {
  const token = request.cookies.get('auth_token')?.value;
  if (!token) {
    return NextResponse.json({ error: 'Authentication required' }, { status: 401 });
  }

  const body = await request.text();

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 30000);

  try {
    const response = await fetch(`${API_URL}/deployments`, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${token}`,
        'Content-Type': request.headers.get('content-type') || 'application/json',
      },
      body,
      cache: 'no-store',
      signal: controller.signal,
    });
    clearTimeout(timeoutId);

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      return NextResponse.json(
        { error: data?.detail || data?.error || 'Failed to create deployment' },
        { status: response.status },
      );
    }
    return NextResponse.json(data);
  } catch (error) {
    clearTimeout(timeoutId);
    if ((error as Error)?.name !== 'AbortError') {
      console.error('Error creating deployment:', error);
    }
    return NextResponse.json({ error: 'Deployment service unavailable' }, { status: 503 });
  }
}
