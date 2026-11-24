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

export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const url = path.startsWith('http') || path.startsWith('/api/backend') ? path : `${API_BASE}${path}`;
  const first = await fetch(url, { ...init, credentials: 'include' });
  if (first.status !== 401 || path.startsWith('/api/auth/')) {
    return first;
  }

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

export async function logoutClient(): Promise<void> {
  await signOutAction().catch(() => null);
  if (typeof window !== 'undefined') {
    window.location.assign('/login');
  }
}
