import { NextRequest, NextResponse } from 'next/server';
import {
  DEFAULT_ACCESS_TOKEN_COOKIE,
  DEFAULT_REFRESH_TOKEN_COOKIE,
  updateSession
} from '@insforge/sdk/ssr/middleware';
import {
  extractSetCookieHeaders,
  getInsforgeCookieOptions,
  isInsforgeEnabled,
  NATIVE_ACCESS_COOKIE,
  NATIVE_REFRESH_COOKIE,
  parseSetCookieHeader,
  resolveInternalBackendUrl
} from '@/lib/cookie-config';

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
  const hasNativeAccess = Boolean(request.cookies.get(NATIVE_ACCESS_COOKIE)?.value);
  const hasInsforgeAccess = Boolean(request.cookies.get(DEFAULT_ACCESS_TOKEN_COOKIE)?.value);
  let hasValidSession = hasNativeAccess || hasInsforgeAccess;

  if (isInsforgeEnabled()) {
    const baseUrl = (process.env.NEXT_PUBLIC_INSFORGE_URL ?? '').trim();
    const anonKey = (process.env.NEXT_PUBLIC_INSFORGE_ANON_KEY ?? '').trim();
    const session = await updateSession({
      baseUrl,
      anonKey,
      requestCookies: request.cookies,
      responseCookies: response.cookies,
      options: getInsforgeCookieOptions()
    }).catch(() => null);

    if (session?.accessToken) {
      hasValidSession = true;
    } else if (
      session &&
      !session.accessToken &&
      !hasNativeAccess &&
      !request.cookies.get(DEFAULT_REFRESH_TOKEN_COOKIE)?.value
    ) {
      hasValidSession = false;
    }
  }

  if (!hasValidSession) {
    const nativeRefresh = request.cookies.get(NATIVE_REFRESH_COOKIE)?.value;
    if (nativeRefresh) {
      const refreshed = await fetch(
        `${resolveInternalBackendUrl(request.nextUrl.origin)}/api/v1/auth/refresh`,
        {
          method: 'POST',
          headers: { cookie: `${NATIVE_REFRESH_COOKIE}=${nativeRefresh}` },
          cache: 'no-store'
        }
      ).catch(() => null);
      if (refreshed?.ok) {
        for (const raw of extractSetCookieHeaders(refreshed.headers)) {
          const parsed = parseSetCookieHeader(raw);
          if (!parsed) continue;
          response.cookies.set(parsed.name, parsed.value, {
            httpOnly: parsed.httpOnly,
            secure: parsed.secure,
            sameSite: parsed.sameSite,
            path: parsed.path,
            maxAge: parsed.maxAge
          });
        }
        hasValidSession = true;
      }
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
