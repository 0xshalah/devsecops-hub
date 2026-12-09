import type { AuthCookieOptions } from '@insforge/sdk/ssr/middleware';

export const NATIVE_ACCESS_COOKIE = 'dsh_access';
export const NATIVE_REFRESH_COOKIE = 'dsh_refresh';
export const NATIVE_ACTIVE_WS_COOKIE = 'dsh_active_workspace';

export function isCookieSecure(): boolean {
  const raw = (process.env.COOKIE_SECURE ?? '').trim().toLowerCase();
  if (raw === 'false' || raw === '0') {
    return false;
  }
  if (raw === 'true' || raw === '1') {
    return true;
  }
  return process.env.NODE_ENV === 'production';
}

export function getInsforgeCookieOptions(): AuthCookieOptions {
  const secure = isCookieSecure();
  return {
    accessToken: { secure },
    refreshToken: { secure }
  };
}

export function isInsforgeEnabled(): boolean {
  const mode = (process.env.AUTH_MODE ?? '').trim().toLowerCase();
  if (mode === 'native') {
    return false;
  }
  const baseUrl = (process.env.NEXT_PUBLIC_INSFORGE_URL ?? '').trim();
  const anonKey = (process.env.NEXT_PUBLIC_INSFORGE_ANON_KEY ?? '').trim();
  if (!baseUrl || !anonKey) {
    return false;
  }
  const loweredUrl = baseUrl.toLowerCase();
  const loweredKey = anonKey.toLowerCase();
  if (
    loweredUrl.includes('placeholder') ||
    loweredUrl.endsWith('.invalid') ||
    loweredKey.startsWith('placeholder') ||
    loweredKey.startsWith('ci-placeholder')
  ) {
    return false;
  }
  return true;
}

export function resolveInternalBackendUrl(fallbackOrigin?: string): string {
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
  if (configured.startsWith('/') && fallbackOrigin) {
    return `${fallbackOrigin}${configured}`.replace(/\/$/, '');
  }
  return configured.replace(/\/$/, '');
}

export interface ParsedSetCookie {
  name: string;
  value: string;
  path: string;
  httpOnly: boolean;
  secure: boolean;
  sameSite: 'lax' | 'strict' | 'none';
  maxAge?: number;
}

export function parseSetCookieHeader(raw: string): ParsedSetCookie | null {
  const parts = raw.split(';').map((p) => p.trim());
  const first = parts[0];
  if (!first || !first.includes('=')) {
    return null;
  }
  const eqIdx = first.indexOf('=');
  const name = first.slice(0, eqIdx).trim();
  const value = first.slice(eqIdx + 1).trim();
  if (!name) {
    return null;
  }

  let path = '/';
  let httpOnly = true;
  let sameSite: 'lax' | 'strict' | 'none' = 'lax';
  let maxAge: number | undefined;

  for (const attr of parts.slice(1)) {
    const [kRaw, ...vParts] = attr.split('=');
    const k = kRaw.trim().toLowerCase();
    const v = vParts.join('=').trim();
    if (k === 'path' && v) {
      path = v;
    } else if (k === 'max-age') {
      const parsed = Number.parseInt(v, 10);
      if (!Number.isNaN(parsed)) {
        maxAge = parsed;
      }
    } else if (k === 'samesite') {
      const low = v.toLowerCase();
      if (low === 'strict' || low === 'none' || low === 'lax') {
        sameSite = low;
      }
    } else if (k === 'httponly') {
      httpOnly = true;
    }
  }

  return {
    name,
    value,
    path,
    httpOnly,
    secure: isCookieSecure(),
    sameSite,
    maxAge
  };
}

export function extractSetCookieHeaders(headers: Headers): string[] {
  if (typeof headers.getSetCookie === 'function') {
    return headers.getSetCookie();
  }
  const single = headers.get('set-cookie');
  return single ? [single] : [];
}
