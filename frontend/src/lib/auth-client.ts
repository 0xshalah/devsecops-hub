import { signOutAction } from '@/app/actions/auth';

export const API_BASE = '/api/backend';

export type WorkspaceRole = 'owner' | 'appsec' | 'developer' | 'auditor';

export interface AuthMeResponse {
  user: {
    id: string;
    email: string;
    full_name: string;
    avatar_url: string | null;
  };
  active_workspace: {
    id: string;
    name: string;
    slug: string;
    mode: 'personal' | 'team';
    role: WorkspaceRole;
  };
  workspaces: {
    id: string;
    name: string;
    slug: string;
    mode: 'personal' | 'team';
    role: WorkspaceRole;
  }[];
  role: WorkspaceRole;
  permissions: string[];
}

/** Only allow relative paths starting with a single '/' to prevent Open Redirect. */
export function sanitizeNextPath(raw: string | null | undefined, fallback = '/dashboard/overview'): string {
  if (!raw) return fallback;
  const trimmed = raw.trim();
  if (!trimmed.startsWith('/') || trimmed.startsWith('//') || trimmed.includes('\\')) {
    return fallback;
  }
  return trimmed;
}

interface CachedGetEntry {
  status: number;
  statusText: string;
  headers: [string, string][];
  body: ArrayBuffer;
  storedAt: number;
}

const GET_CACHE_TTL_MS = 15_000;
const inFlightGets = new Map<string, Promise<Response>>();
const getCache = new Map<string, CachedGetEntry>();
let activeWorkspaceScope = 'default';

export function setApiWorkspaceScope(workspaceId: string | null | undefined): void {
  const nextScope = workspaceId || 'default';
  if (nextScope !== activeWorkspaceScope) {
    activeWorkspaceScope = nextScope;
    invalidateApiCache();
  }
}

export function invalidateApiCache(): void {
  getCache.clear();
  inFlightGets.clear();
}

function buildResponseFromEntry(entry: CachedGetEntry): Response {
  return new Response(entry.body.slice(0), {
    status: entry.status,
    statusText: entry.statusText,
    headers: entry.headers
  });
}

let refreshInFlight: Promise<boolean> | null = null;

async function silentRefresh(): Promise<boolean> {
  if (!refreshInFlight) {
    refreshInFlight = fetch('/api/auth/refresh', {
      method: 'POST',
      credentials: 'include'
    })
      .then((res) => res.ok)
      .catch(() => false)
      .finally(() => {
        refreshInFlight = null;
      });
  }
  return refreshInFlight;
}

async function rawFetchWithRefresh(url: string, path: string, init: RequestInit): Promise<Response> {
  const first = await fetch(url, { ...init, credentials: 'include' });
  if (first.status !== 401 || path.startsWith('/api/auth/')) {
    return first;
  }

  invalidateApiCache();
  const refreshed = await silentRefresh();
  if (refreshed) {
    return fetch(url, { ...init, credentials: 'include' });
  }

  if (typeof window !== 'undefined' && !window.location.pathname.startsWith('/login')) {
    const next = sanitizeNextPath(`${window.location.pathname}${window.location.search}`);
    window.location.assign(`/login?next=${encodeURIComponent(next)}`);
  }
  return first;
}

export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const url = path.startsWith('http') || path.startsWith('/api/backend') ? path : `${API_BASE}${path}`;
  const method = (init.method ?? 'GET').toUpperCase();

  // Any mutation immediately invalidates client-side GET SWR cache
  if (method !== 'GET' && method !== 'HEAD') {
    invalidateApiCache();
    return rawFetchWithRefresh(url, path, init);
  }

  // Skip SWR cache/dedup when caller provides a custom AbortSignal or explicit no-store
  const canCache = typeof window !== 'undefined' && !init.signal && init.cache !== 'no-store';
  if (!canCache) {
    return rawFetchWithRefresh(url, path, init);
  }

  const cacheKey = `${activeWorkspaceScope}::${url}`;
  const cached = getCache.get(cacheKey);
  const now = Date.now();

  const triggerNetwork = (): Promise<Response> => {
    const existing = inFlightGets.get(cacheKey);
    if (existing) {
      return existing.then((res) => res.clone());
    }
    const reqPromise = rawFetchWithRefresh(url, path, init)
      .then(async (res) => {
        if (res.ok && res.status === 200) {
          const cloned = res.clone();
          const body = await cloned.arrayBuffer();
          getCache.set(cacheKey, {
            status: res.status,
            statusText: res.statusText,
            headers: Array.from(res.headers.entries()),
            body,
            storedAt: Date.now()
          });
        }
        return res;
      })
      .finally(() => {
        inFlightGets.delete(cacheKey);
      });
    inFlightGets.set(cacheKey, reqPromise);
    return reqPromise.then((res) => res.clone());
  };

  if (cached && now - cached.storedAt < GET_CACHE_TTL_MS) {
    // Stale-while-revalidate: serve fresh-enough cache immediately and refresh in background if >5s old
    if (now - cached.storedAt > 5_000) {
      void triggerNetwork().catch(() => null);
    }
    return buildResponseFromEntry(cached);
  }

  return triggerNetwork();
}

export async function logoutClient(): Promise<void> {
  invalidateApiCache();
  await signOutAction().catch(() => null);
  if (typeof window !== 'undefined') {
    window.location.assign('/login');
  }
}
