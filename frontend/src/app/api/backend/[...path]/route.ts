import { cookies } from 'next/headers';
import { NextRequest, NextResponse } from 'next/server';
import {
  DEFAULT_ACCESS_TOKEN_COOKIE,
  DEFAULT_REFRESH_TOKEN_COOKIE,
  refreshAuth,
  setAuthCookies
} from '@insforge/sdk/ssr';
import { getInsforgeConfig } from '@/lib/insforge-server';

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

async function proxyRequest(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> }
): Promise<NextResponse> {
  const { path } = await context.params;
  const targetPath = `/${path.join('/')}`;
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
  const contentType = request.headers.get('content-type');
  if (contentType) {
    headers.set('content-type', contentType);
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
      cache: 'no-store'
    });
  } catch {
    return NextResponse.json(
      { detail: 'FastAPI Security Control Plane is unreachable.' },
      { status: 502 }
    );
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
  const upstreamSetCookie = upstream.headers.get('set-cookie');
  if (upstreamSetCookie) {
    response.headers.append('set-cookie', upstreamSetCookie);
  }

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
