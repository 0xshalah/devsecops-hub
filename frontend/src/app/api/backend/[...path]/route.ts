import { cookies } from 'next/headers';
import { NextRequest, NextResponse } from 'next/server';
import {
  DEFAULT_ACCESS_TOKEN_COOKIE,
  DEFAULT_REFRESH_TOKEN_COOKIE,
  refreshAuth,
  setAuthCookies
} from '@insforge/sdk/ssr';
import { getInsforgeConfig } from '@/lib/insforge-server';

const UPSTREAM_TIMEOUT_MS = 25_000;
const HOP_BY_HOP_HEADERS = new Set([
  'connection',
  'keep-alive',
  'proxy-authenticate',
  'proxy-authorization',
  'te',
  'trailers',
  'transfer-encoding',
  'upgrade',
  'host',
  'content-length'
]);

const ALLOWED_PREFIXES = ['/api/v1/', '/health'];
const SAFE_SEGMENT_RE = /^[a-zA-Z0-9._:-]+$/;

function hasControlChars(value: string): boolean {
  for (let i = 0; i < value.length; i += 1) {
    const code = value.charCodeAt(i);
    if (code <= 0x1f || code === 0x7f) {
      return true;
    }
  }
  return false;
}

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

function validateTargetPath(rawPathname: string, segments: string[]): string | null {
  if (!Array.isArray(segments) || segments.length === 0) {
    return null;
  }

  const rawSuffix = rawPathname.replace(/^\/api\/backend/, '');
  const loweredRaw = rawSuffix.toLowerCase();
  if (
    loweredRaw.includes('..') ||
    loweredRaw.includes('%2e') ||
    loweredRaw.includes('%2f') ||
    loweredRaw.includes('%5c') ||
    rawSuffix.includes('\\') ||
    rawSuffix.includes('@') ||
    rawSuffix.includes('//') ||
    hasControlChars(rawSuffix)
  ) {
    return null;
  }

  for (const seg of segments) {
    if (
      !seg ||
      seg === '.' ||
      seg === '..' ||
      seg.includes('..') ||
      seg.includes('\\') ||
      seg.includes('@') ||
      seg.includes('/') ||
      hasControlChars(seg) ||
      !SAFE_SEGMENT_RE.test(seg)
    ) {
      return null;
    }
  }

  const targetPath = `/${segments.join('/')}`;
  const isAllowed =
    targetPath === '/health' ||
    ALLOWED_PREFIXES.some((prefix) => targetPath.startsWith(prefix));
  return isAllowed ? targetPath : null;
}

function noStoreJson(body: Record<string, unknown>, status: number): NextResponse {
  const res = NextResponse.json(body, { status });
  res.headers.set('Cache-Control', 'private, no-store');
  return res;
}

async function proxyRequest(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> }
): Promise<NextResponse> {
  const proxyStart = performance.now();
  const { path } = await context.params;
  const targetPath = validateTargetPath(request.nextUrl.pathname, path);
  if (!targetPath) {
    return noStoreJson({ detail: 'Invalid backend proxy path' }, 400);
  }

  const search = request.nextUrl.search;
  const backendBase = resolveBackendBase(request);
  const targetUrl = `${backendBase}${targetPath}${search}`;

  const cookieStore = await cookies();
  let accessToken = cookieStore.get(DEFAULT_ACCESS_TOKEN_COOKIE)?.value ?? null;
  let refreshedTokens: { accessToken: string; refreshToken?: string | null } | null = null;

  if (!accessToken && cookieStore.get(DEFAULT_REFRESH_TOKEN_COOKIE)?.value) {
    const { baseUrl, anonKey } = getInsforgeConfig();
    const refreshed = await refreshAuth({ baseUrl, anonKey, cookies: cookieStore });
    if (refreshed.accessToken) {
      accessToken = refreshed.accessToken;
      refreshedTokens = {
        accessToken: refreshed.accessToken,
        refreshToken: refreshed.refreshToken
      };
    }
  }

  const headers = new Headers();
  const forwardableClientHeaders = ['content-type', 'accept', 'x-request-id'];
  for (const name of forwardableClientHeaders) {
    if (HOP_BY_HOP_HEADERS.has(name)) continue;
    const value = request.headers.get(name);
    if (value) {
      headers.set(name, value);
    }
  }

  const workspaceHeader = request.headers.get('x-workspace-id');
  if (workspaceHeader) {
    headers.set('x-workspace-id', workspaceHeader);
  } else {
    const activeWsCookie = cookieStore.get('dsh_active_workspace')?.value;
    if (activeWsCookie) {
      headers.set('x-workspace-id', activeWsCookie);
    }
  }
  if (accessToken) {
    headers.set('authorization', `Bearer ${accessToken}`);
  }

  const method = request.method.toUpperCase();
  const hasBody = method !== 'GET' && method !== 'HEAD';
  const body = hasBody ? await request.arrayBuffer() : undefined;

  let upstream: Response;
  try {
    upstream = await fetch(targetUrl, {
      method,
      headers,
      body,
      cache: 'no-store',
      signal: AbortSignal.timeout(UPSTREAM_TIMEOUT_MS)
    });
  } catch (err) {
    const isTimeout =
      err instanceof Error && (err.name === 'TimeoutError' || err.name === 'AbortError');
    if (isTimeout) {
      return noStoreJson({ detail: 'Backend request timed out.' }, 504);
    }
    return noStoreJson({ detail: 'Security Control Plane is unreachable.' }, 502);
  }

  const responseBody = await upstream.arrayBuffer();
  const response = new NextResponse(responseBody, {
    status: upstream.status,
    statusText: upstream.statusText
  });

  const upstreamContentType = upstream.headers.get('content-type');
  if (upstreamContentType) {
    response.headers.set('content-type', upstreamContentType);
  }
  const upstreamRequestId = upstream.headers.get('x-request-id');
  if (upstreamRequestId) {
    response.headers.set('x-request-id', upstreamRequestId);
  }
  const upstreamSetCookie = upstream.headers.get('set-cookie');
  if (upstreamSetCookie) {
    response.headers.append('set-cookie', upstreamSetCookie);
  }
  const upstreamRegion = upstream.headers.get('x-backend-region') || process.env.VERCEL_REGION;
  if (upstreamRegion) {
    response.headers.set('X-Backend-Region', upstreamRegion);
  }
  const bffDur = (performance.now() - proxyStart).toFixed(2);
  const upstreamTiming = upstream.headers.get('server-timing');
  response.headers.set(
    'Server-Timing',
    upstreamTiming ? `${upstreamTiming}, bff;dur=${bffDur}` : `bff;dur=${bffDur}`
  );
  response.headers.set('Cache-Control', 'private, no-store');

  if (refreshedTokens) {
    setAuthCookies(response.cookies, refreshedTokens);
  }

  return response;
}

export const GET = proxyRequest;
export const POST = proxyRequest;
export const PUT = proxyRequest;
export const PATCH = proxyRequest;
export const DELETE = proxyRequest;
