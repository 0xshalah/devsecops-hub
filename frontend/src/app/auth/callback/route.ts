import crypto from 'node:crypto';
import { NextRequest, NextResponse } from 'next/server';
import {
  clearAuthCookies,
  createAuthActions,
  DEFAULT_ACCESS_TOKEN_COOKIE
} from '@insforge/sdk/ssr';
import { sanitizeNextPath } from '@/lib/auth-client';
import {
  getInsforgeConfig,
  getInsforgeCookieOptions,
  isCookieSecure
} from '@/lib/insforge-server';

const OAUTH_STATE_COOKIE = 'dsh_oauth_state';
const OAUTH_VERIFIER_COOKIE = 'dsh_oauth_verifier';
const OAUTH_NEXT_COOKIE = 'dsh_oauth_next';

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

function clearOAuthTempCookies(response: NextResponse): void {
  const clearOpts = {
    httpOnly: true,
    secure: isCookieSecure(),
    sameSite: 'lax' as const,
    path: '/auth/callback',
    maxAge: 0
  };
  response.cookies.set(OAUTH_STATE_COOKIE, '', clearOpts);
  response.cookies.set(OAUTH_VERIFIER_COOKIE, '', clearOpts);
  response.cookies.set(OAUTH_NEXT_COOKIE, '', clearOpts);
}

function safeStateEquals(expected: string, actual: string): boolean {
  const a = Buffer.from(expected, 'utf8');
  const b = Buffer.from(actual, 'utf8');
  if (a.length === 0 || a.length !== b.length) {
    return false;
  }
  return crypto.timingSafeEqual(a, b);
}

function redirectWithError(request: NextRequest, code: string, clearSession = false): NextResponse {
  const url = new URL('/login', request.nextUrl.origin);
  url.searchParams.set('error', code);
  const response = NextResponse.redirect(url);
  clearOAuthTempCookies(response);
  if (clearSession) {
    clearAuthCookies(response.cookies, { options: getInsforgeCookieOptions() });
  }
  return response;
}

export async function GET(request: NextRequest): Promise<NextResponse> {
  const { searchParams } = request.nextUrl;
  const oauthError = searchParams.get('error');
  if (oauthError) {
    return redirectWithError(request, 'oauth_failed');
  }

  const code = (searchParams.get('insforge_code') ?? searchParams.get('code') ?? '').trim();
  const returnedState = (searchParams.get('state') ?? '').trim();
  const storedState = (request.cookies.get(OAUTH_STATE_COOKIE)?.value ?? '').trim();
  const codeVerifier = request.cookies.get(OAUTH_VERIFIER_COOKIE)?.value || undefined;
  const rawNext = request.cookies.get(OAUTH_NEXT_COOKIE)?.value ?? searchParams.get('next');
  const safeNext = sanitizeNextPath(rawNext, '/dashboard/overview');

  if (!code || !safeStateEquals(storedState, returnedState)) {
    return redirectWithError(request, 'oauth_state_invalid');
  }

  try {
    const { baseUrl, anonKey } = getInsforgeConfig();
    const redirectTarget = new URL(safeNext, request.nextUrl.origin);
    const successResponse = NextResponse.redirect(redirectTarget);

    const auth = createAuthActions({
      baseUrl,
      anonKey,
      requestCookies: request.cookies,
      responseCookies: successResponse.cookies,
      options: getInsforgeCookieOptions()
    });

    const { error } = await auth.exchangeOAuthCode(code, codeVerifier);
    if (error) {
      return redirectWithError(request, 'oauth_failed', true);
    }

    // Bootstrap personal workspace or enforce invite-only policy in backend control plane
    const accessToken = successResponse.cookies.get(DEFAULT_ACCESS_TOKEN_COOKIE)?.value;
    if (accessToken) {
      const ensureRes = await fetch(
        `${resolveBackendBase(request)}/api/v1/auth/ensure-workspace`,
        {
          method: 'POST',
          headers: {
            authorization: `Bearer ${accessToken}`,
            'content-type': 'application/json',
            'x-auth-flow': 'oauth'
          },
          cache: 'no-store'
        }
      ).catch(() => null);

      if (ensureRes && ensureRes.status === 403) {
        return redirectWithError(request, 'invite_required', true);
      }
    }

    clearOAuthTempCookies(successResponse);
    return successResponse;
  } catch {
    return redirectWithError(request, 'oauth_failed', true);
  }
}
