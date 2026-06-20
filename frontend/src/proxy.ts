import { NextResponse } from 'next/server';
import type { NextRequest } from 'next/server';

/**
 * Proxy for route protection
 * - Redirects unauthenticated users to /login
 * - Redirects authenticated users away from auth pages
 * - DEV_MODE: Set NEXT_PUBLIC_DEV_MODE=true to bypass auth
 */
export function proxy(request: NextRequest) {
  const devMode = process.env.NEXT_PUBLIC_DEV_MODE === 'true';
  if (devMode) {
    return NextResponse.next();
  }

  const token = request.cookies.get('auth_token');
  const { pathname } = request.nextUrl;

  const authPages = ['/login', '/register', '/forgot-password', '/reset-password'];
  const isAuthPage = authPages.some((page) => pathname.startsWith(page));
  const isGitHubCallback = pathname.startsWith('/github/callback');
  const publicPaths = ['/_next', '/api', '/favicon.ico', '/public'];
  const isPublicPath = publicPaths.some((path) => pathname.startsWith(path));

  if (isPublicPath || isGitHubCallback) {
    return NextResponse.next();
  }

  if (!token && !isAuthPage) {
    const loginUrl = new URL('/login', request.url);
    if (pathname !== '/') {
      loginUrl.searchParams.set('redirect', pathname);
    }
    return NextResponse.redirect(loginUrl);
  }

  if (token && isAuthPage) {
    return NextResponse.redirect(new URL('/dashboard', request.url));
  }

  return NextResponse.next();
}

export const config = {
  matcher: [
    '/((?!_next/static|_next/image|favicon.ico|public).*)',
  ],
};
