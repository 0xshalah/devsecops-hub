import { NextRequest, NextResponse } from 'next/server';
import {
  DEFAULT_ACCESS_TOKEN_COOKIE,
  DEFAULT_REFRESH_TOKEN_COOKIE,
  updateSession
} from '@insforge/sdk/ssr/middleware';

function safeNextPath(pathname: string, search: string): string {
  const full = `${pathname}${search}`;
  if (!full.startsWith('/') || full.startsWith('//') || full.includes('\\')) {
    return '/dashboard/overview';
  }
  return full;
}

export async function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  if (!pathname.startsWith('/dashboard')) {
    return NextResponse.next();
  }

  const response = NextResponse.next();
  const baseUrl = process.env.NEXT_PUBLIC_INSFORGE_URL;
  const anonKey = process.env.NEXT_PUBLIC_INSFORGE_ANON_KEY;

  let hasValidSession = Boolean(request.cookies.get(DEFAULT_ACCESS_TOKEN_COOKIE)?.value);

  if (baseUrl && anonKey) {
    const session = await updateSession({
      baseUrl,
      anonKey,
      requestCookies: request.cookies,
      responseCookies: response.cookies
    }).catch(() => null);

    if (session?.accessToken) {
      hasValidSession = true;
    } else if (session && !session.accessToken && !request.cookies.get(DEFAULT_REFRESH_TOKEN_COOKIE)?.value) {
      hasValidSession = false;
    }
  }

  if (hasValidSession) {
    return response;
  }

  const loginUrl = new URL('/login', request.url);
  loginUrl.searchParams.set('next', safeNextPath(pathname, search));
  return NextResponse.redirect(loginUrl);
}

export const config = {
  matcher: ['/dashboard/:path*']
};
