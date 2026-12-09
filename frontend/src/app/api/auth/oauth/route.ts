import crypto from 'node:crypto';
import { NextRequest, NextResponse } from 'next/server';
import { createAuthActions } from '@insforge/sdk/ssr';
import { sanitizeNextPath } from '@/lib/auth-client';
import {
  getInsforgeConfig,
  getInsforgeCookieOptions,
  isCookieSecure
} from '@/lib/insforge-server';

const OAUTH_STATE_COOKIE = 'dsh_oauth_state';
const OAUTH_VERIFIER_COOKIE = 'dsh_oauth_verifier';
const OAUTH_NEXT_COOKIE = 'dsh_oauth_next';

function isAllowedProvider(provider: string): boolean {
  const githubEnabled = process.env.NEXT_PUBLIC_ENABLE_GITHUB_SSO === 'true';
  const oidcProvider = (process.env.NEXT_PUBLIC_OIDC_PROVIDER_ID ?? '').trim();
  if (provider === 'github' && githubEnabled) {
    return true;
  }
  if (oidcProvider && provider === oidcProvider) {
    return true;
  }
  return false;
}

export async function GET(request: NextRequest): Promise<NextResponse> {
  const { searchParams } = request.nextUrl;
  const provider = (searchParams.get('provider') ?? '').trim();
  const safeNext = sanitizeNextPath(searchParams.get('next'), '/dashboard/overview');

  if (!provider || !isAllowedProvider(provider)) {
    return NextResponse.redirect(new URL('/login?error=sso_disabled', request.url));
  }

  const state = crypto.randomBytes(24).toString('base64url');
  const callbackUrl = new URL('/auth/callback', request.nextUrl.origin);
  callbackUrl.searchParams.set('state', state);
  callbackUrl.searchParams.set('next', safeNext);

  try {
    const { baseUrl, anonKey } = getInsforgeConfig();
    const probeResponse = NextResponse.next();
    const auth = createAuthActions({
      baseUrl,
      anonKey,
      requestCookies: request.cookies,
      responseCookies: probeResponse.cookies,
      options: getInsforgeCookieOptions()
    });

    const { data, error } = await auth.signInWithOAuth(provider, {
      redirectTo: callbackUrl.toString(),
      skipBrowserRedirect: true
    });

    if (error || !data?.url) {
      return NextResponse.redirect(new URL('/login?error=oauth_failed', request.url));
    }

    const redirectResponse = NextResponse.redirect(data.url);
    const cookieOpts = {
      httpOnly: true,
      secure: isCookieSecure(),
      sameSite: 'lax' as const,
      path: '/auth/callback',
      maxAge: 600
    };

    redirectResponse.cookies.set(OAUTH_STATE_COOKIE, state, cookieOpts);
    redirectResponse.cookies.set(OAUTH_NEXT_COOKIE, safeNext, cookieOpts);
    if (data.codeVerifier) {
      redirectResponse.cookies.set(OAUTH_VERIFIER_COOKIE, data.codeVerifier, cookieOpts);
    }
    return redirectResponse;
  } catch {
    return NextResponse.redirect(new URL('/login?error=oauth_failed', request.url));
  }
}
