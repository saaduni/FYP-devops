import { NextRequest, NextResponse } from 'next/server';

const API_URL = process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

/**
 * Catch-all proxy for /api/deployments/* routes.
 * Reads auth_token cookie server-side and forwards as Bearer header.
 */

export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ path: string[] }> },
) {
  const { path } = await params;
  return proxyRequest(request, path);
}

export async function POST(
  request: NextRequest,
  { params }: { params: Promise<{ path: string[] }> },
) {
  const { path } = await params;
  return proxyRequest(request, path);
}

export async function PUT(
  request: NextRequest,
  { params }: { params: Promise<{ path: string[] }> },
) {
  const { path } = await params;
  return proxyRequest(request, path);
}

export async function DELETE(
  request: NextRequest,
  { params }: { params: Promise<{ path: string[] }> },
) {
  const { path } = await params;
  return proxyRequest(request, path);
}

async function proxyRequest(request: NextRequest, pathSegments: string[]) {
  const token = request.cookies.get('auth_token')?.value;
  if (!token) {
    return NextResponse.json({ error: 'Authentication required' }, { status: 401 });
  }

  const subPath = pathSegments.join('/');
  const search = request.nextUrl.searchParams.toString();
  const backendUrl = `${API_URL}/deployments/${subPath}${search ? `?${search}` : ''}`;

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 30000);

  try {
    const headers: Record<string, string> = {
      Authorization: `Bearer ${token}`,
    };

    const contentType = request.headers.get('content-type');
    if (contentType && request.method !== 'GET') {
      headers['Content-Type'] = contentType;
    }

    const fetchOptions: RequestInit = {
      method: request.method,
      headers,
      cache: 'no-store' as RequestCache,
      signal: controller.signal,
    };

    if (request.method !== 'GET' && request.method !== 'DELETE') {
      fetchOptions.body = await request.text();
    }

    const response = await fetch(backendUrl, fetchOptions);
    clearTimeout(timeoutId);

    const data = await response.text();
    let parsed;
    try {
      parsed = JSON.parse(data);
    } catch {
      return new NextResponse(data, {
        status: response.status,
        headers: { 'Content-Type': response.headers.get('content-type') || 'text/plain' },
      });
    }

    if (!response.ok) {
      return NextResponse.json(
        { error: parsed?.detail || parsed?.error || `Request failed with status ${response.status}` },
        { status: response.status },
      );
    }

    return NextResponse.json(parsed);
  } catch (error) {
    clearTimeout(timeoutId);
    if ((error as Error)?.name !== 'AbortError') {
      console.error(`Error proxying /api/deployments/${subPath}:`, error);
    }
    return NextResponse.json(
      { error: 'Deployment service unavailable' },
      { status: 503 },
    );
  }
}
