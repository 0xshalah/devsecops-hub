'use server';

import { cookies } from 'next/headers';
import {
  extractSetCookieHeaders,
  isInsforgeEnabled,
  NATIVE_ACCESS_COOKIE,
  NATIVE_ACTIVE_WS_COOKIE,
  NATIVE_REFRESH_COOKIE,
  parseSetCookieHeader,
  resolveInternalBackendUrl
} from '@/lib/cookie-config';
import { getInsforgeAuthActions } from '@/lib/insforge-server';

export interface AuthActionResult {
  ok: boolean;
  error?: string;
  requireEmailVerification?: boolean;
}

async function applyBackendCookies(headers: Headers): Promise<void> {
  const cookieStore = await cookies();
  for (const raw of extractSetCookieHeaders(headers)) {
    const parsed = parseSetCookieHeader(raw);
    if (!parsed) continue;
    cookieStore.set(parsed.name, parsed.value, {
      httpOnly: parsed.httpOnly,
      secure: parsed.secure,
      sameSite: parsed.sameSite,
      path: parsed.path,
      maxAge: parsed.maxAge
    });
  }
}

async function readErrorDetail(res: Response, fallback: string): Promise<string> {
  const body = (await res.json().catch(() => null)) as { detail?: unknown; message?: unknown } | null;
  if (typeof body?.detail === 'string' && body.detail.trim()) {
    return body.detail;
  }
  if (typeof body?.message === 'string' && body.message.trim()) {
    return body.message;
  }
  return fallback;
}

export async function signInAction(input: {
  email: string;
  password: string;
}): Promise<AuthActionResult> {
  const email = input.email.trim().toLowerCase();
  if (!email || !input.password) {
    return { ok: false, error: 'Email and password are required.' };
  }

  if (isInsforgeEnabled()) {
    const auth = await getInsforgeAuthActions();
    const { error } = await auth.signInWithPassword({
      email,
      password: input.password
    });
    if (error) {
      return { ok: false, error: error.message || 'Invalid email or password.' };
    }
    return { ok: true };
  }

  const res = await fetch(`${resolveInternalBackendUrl()}/api/v1/auth/login`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ email, password: input.password }),
    cache: 'no-store'
  }).catch(() => null);

  if (!res) {
    return { ok: false, error: 'Security Control Plane is unreachable.' };
  }
  if (!res.ok) {
    return { ok: false, error: await readErrorDetail(res, 'Invalid email or password.') };
  }

  await applyBackendCookies(res.headers);
  return { ok: true };
}

export async function signUpAction(input: {
  email: string;
  password: string;
  name?: string;
}): Promise<AuthActionResult> {
  if (process.env.NEXT_PUBLIC_ALLOW_SELF_SIGNUP !== 'true') {
    return { ok: false, error: 'Self-registration is disabled for this workspace.' };
  }

  const email = input.email.trim().toLowerCase();
  if (!email || input.password.length < 12) {
    return { ok: false, error: 'Provide a valid email and a password of at least 12 characters.' };
  }

  if (isInsforgeEnabled()) {
    const auth = await getInsforgeAuthActions();
    const { data, error } = await auth.signUp({
      email,
      password: input.password,
      name: input.name?.trim() || undefined
    });
    if (error) {
      return { ok: false, error: error.message || 'Registration failed.' };
    }
    return {
      ok: true,
      requireEmailVerification: Boolean(data?.requireEmailVerification)
    };
  }

  const res = await fetch(`${resolveInternalBackendUrl()}/api/v1/auth/register`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({
      email,
      password: input.password,
      full_name: input.name?.trim() || email.split('@')[0] || 'User'
    }),
    cache: 'no-store'
  }).catch(() => null);

  if (!res) {
    return { ok: false, error: 'Security Control Plane is unreachable.' };
  }
  if (!res.ok) {
    return { ok: false, error: await readErrorDetail(res, 'Registration failed.') };
  }

  await applyBackendCookies(res.headers);
  return { ok: true };
}

export async function signOutAction(): Promise<AuthActionResult> {
  if (isInsforgeEnabled()) {
    const auth = await getInsforgeAuthActions();
    await auth.signOut();
  }

  const cookieStore = await cookies();
  const nativeAccess = cookieStore.get(NATIVE_ACCESS_COOKIE)?.value;
  if (nativeAccess) {
    await fetch(`${resolveInternalBackendUrl()}/api/v1/auth/logout`, {
      method: 'POST',
      headers: { cookie: `${NATIVE_ACCESS_COOKIE}=${nativeAccess}` },
      cache: 'no-store'
    }).catch(() => null);
  }
  cookieStore.delete(NATIVE_ACCESS_COOKIE);
  cookieStore.delete(NATIVE_REFRESH_COOKIE);
  cookieStore.delete(NATIVE_ACTIVE_WS_COOKIE);
  return { ok: true };
}
