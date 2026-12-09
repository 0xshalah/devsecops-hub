import { cookies } from 'next/headers';
import { NextRequest, NextResponse } from 'next/server';
import { DEFAULT_ACCESS_TOKEN_COOKIE } from '@insforge/sdk/ssr';
import {
  NATIVE_ACCESS_COOKIE,
  NATIVE_ACTIVE_WS_COOKIE,
  NATIVE_REFRESH_COOKIE
} from '@/lib/cookie-config';

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

function resolveBackendBase(request: NextRequest): string {
  const configured = (
    process.env.BACKEND_INTERNAL_URL ??
    process.env.FASTAPI_BACKEND_URL ??
    process.env.NEXT_PUBLIC_BACKEND_URL ??
    process.env.NEXT_PUBLIC_API_URL ??
    ''
  ).trim();
  if (!configured) {
    return 'http://localhost:8000';
  }
  if (configured.startsWith('/')) {
    return `${request.nextUrl.origin}${configured}`.replace(/\/$/, '');
  }
  return configured.replace(/\/$/, '');
}

async function buildForwardHeaders(request: NextRequest): Promise<Headers> {
  const cookieStore = await cookies();
  const headers = new Headers();
  headers.set('Accept', 'text/event-stream');

  const lastEventId = request.headers.get('last-event-id');
  if (lastEventId) {
    headers.set('Last-Event-ID', lastEventId);
  }

  const forwardedCookies: string[] = [];
  const nativeAccess = cookieStore.get(NATIVE_ACCESS_COOKIE)?.value;
  const nativeRefresh = cookieStore.get(NATIVE_REFRESH_COOKIE)?.value;
  const activeWs = cookieStore.get(NATIVE_ACTIVE_WS_COOKIE)?.value;
  const insforgeAccess = cookieStore.get(DEFAULT_ACCESS_TOKEN_COOKIE)?.value;

  if (nativeAccess) {
    forwardedCookies.push(`${NATIVE_ACCESS_COOKIE}=${nativeAccess}`);
  } else if (insforgeAccess) {
    headers.set('Authorization', `Bearer ${insforgeAccess}`);
  }
  if (nativeRefresh) {
    forwardedCookies.push(`${NATIVE_REFRESH_COOKIE}=${nativeRefresh}`);
  }
  if (activeWs) {
    forwardedCookies.push(`${NATIVE_ACTIVE_WS_COOKIE}=${activeWs}`);
  }
  if (forwardedCookies.length > 0) {
    headers.set('cookie', forwardedCookies.join('; '));
  }
  return headers;
}

export async function GET(request: NextRequest) {
  if (process.env.REALTIME_SSE_DISABLED === '1') {
    return NextResponse.json(
      { detail: 'SSE stream disabled at proxy; use polling fallback' },
      { status: 503, headers: { 'Cache-Control': 'no-store' } }
    );
  }

  const params = new URLSearchParams();
  for (const key of ['after_sequence', 'workspace_id', 'max_events']) {
    const val = request.nextUrl.searchParams.get(key);
    if (val !== null) {
      params.set(key, val);
    }
  }
  const qs = params.toString();
  const upstreamUrl = `${resolveBackendBase(request)}/api/v1/events/stream${qs ? `?${qs}` : ''}`;

  const controller = new AbortController();
  const onAbort = () => controller.abort();
  request.signal.addEventListener('abort', onAbort, { once: true });

  try {
    const headers = await buildForwardHeaders(request);
    const upstream = await fetch(upstreamUrl, {
      method: 'GET',
      headers,
      cache: 'no-store',
      signal: controller.signal
    });

    if (!upstream.ok || !upstream.body) {
      return NextResponse.json(
        { detail: 'Realtime stream unavailable' },
        { status: upstream.status || 502, headers: { 'Cache-Control': 'no-store' } }
      );
    }

    return new Response(upstream.body, {
      status: upstream.status,
      headers: {
        'Content-Type': 'text/event-stream; charset=utf-8',
        'Cache-Control': 'no-cache, no-transform',
        Connection: 'keep-alive',
        'X-Accel-Buffering': 'no'
      }
    });
  } catch {
    return NextResponse.json(
      { detail: 'Realtime upstream unreachable' },
      { status: 502, headers: { 'Cache-Control': 'no-store' } }
    );
  }
}
