import { NextRequest, NextResponse } from 'next/server';

const API_URL = process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ appId: string }> },
) {
  const { appId } = await context.params;

  try {
    const token = request.cookies.get('auth_token')?.value;
    if (!token) {
      return NextResponse.json({ error: 'Authentication required' }, { status: 401 });
    }

    const limit = request.nextUrl.searchParams.get('limit') || '20';
    const response = await fetch(
      `${API_URL}/deployments?app_id=${encodeURIComponent(appId)}&limit=${encodeURIComponent(limit)}`,
      {
        headers: { Authorization: `Bearer ${token}` },
        cache: 'no-store',
      },
    );

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      return NextResponse.json(
        { error: data?.detail || data?.error || 'Failed to fetch deployments' },
        { status: response.status },
      );
    }

    const deployments = Array.isArray(data) ? data : (Array.isArray(data?.data) ? data.data : []);
    return NextResponse.json({ deployments });
  } catch (error) {
    console.error('Error proxying application deployments:', error);
    return NextResponse.json({ error: 'Failed to fetch deployments' }, { status: 500 });
  }
}
