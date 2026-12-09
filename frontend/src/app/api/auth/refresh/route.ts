import { cookies } from 'next/headers';
import { NextRequest, NextResponse } from 'next/server';
import { createRefreshAuthRouter } from '@insforge/sdk/ssr';
import {
  extractSetCookieHeaders,
  getInsforgeCookieOptions,
  isInsforgeEnabled,
  NATIVE_REFRESH_COOKIE,
  parseSetCookieHeader,
  resolveInternalBackendUrl
} from '@/lib/cookie-config';
import { getInsforgeConfig } from '@/lib/insforge-server';

export async function POST(request: NextRequest) {
  if (isInsforgeEnabled()) {
    const { baseUrl, anonKey } = getInsforgeConfig();
    const router = createRefreshAuthRouter({
      baseUrl,
      anonKey,
      options: getInsforgeCookieOptions()
    });
    return router.POST(request);
  }

  const cookieStore = await cookies();
  const refresh = cookieStore.get(NATIVE_REFRESH_COOKIE)?.value;
  if (!refresh) {
    return NextResponse.json({ detail: 'Missing refresh cookie' }, { status: 401 });
  }

  const upstream = await fetch(
    `${resolveInternalBackendUrl(request.nextUrl.origin)}/api/v1/auth/refresh`,
    {
      method: 'POST',
      headers: { cookie: `${NATIVE_REFRESH_COOKIE}=${refresh}` },
      cache: 'no-store'
    }
  ).catch(() => null);

  if (!upstream) {
    return NextResponse.json({ detail: 'Security Control Plane is unreachable.' }, { status: 502 });
  }

  const body = await upstream.arrayBuffer();
  const response = new NextResponse(body, {
    status: upstream.status,
    headers: { 'content-type': upstream.headers.get('content-type') || 'application/json' }
  });
  for (const raw of extractSetCookieHeaders(upstream.headers)) {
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
  return response;
}
