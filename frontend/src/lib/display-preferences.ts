/**
 * Display preferences live in the browser, not the database: density is a device-level taste and
 * `next build` must not depend on a session. A plain cookie mirrors the landing page choice so the
 * server redirect at /dashboard can honour it on the first request after login.
 */

export type TableDensity = 'comfortable' | 'compact';

export const LANDING_PAGES = ['overview', 'findings', 'scan-runs', 'notifications'] as const;
export type LandingPage = (typeof LANDING_PAGES)[number];

export interface DisplayPreferences {
  density: TableDensity;
  landingPage: LandingPage;
}

const STORAGE_KEY = 'dsh.display';
const LANDING_COOKIE = 'dsh_landing';
const SERVER_SNAPSHOT = JSON.stringify({ density: 'comfortable', landingPage: 'overview' });

export const DISPLAY_DEFAULTS: DisplayPreferences = {
  density: 'comfortable',
  landingPage: 'overview'
};

const listeners = new Set<() => void>();

function parse(raw: string | null): DisplayPreferences {
  if (!raw) return DISPLAY_DEFAULTS;
  try {
    const value = JSON.parse(raw) as Partial<DisplayPreferences>;
    const density: TableDensity = value.density === 'compact' ? 'compact' : 'comfortable';
    const landingPage = isLandingPage(value.landingPage) ? value.landingPage : 'overview';
    return { density, landingPage };
  } catch {
    return DISPLAY_DEFAULTS;
  }
}

export function isLandingPage(value: unknown): value is LandingPage {
  return typeof value === 'string' && (LANDING_PAGES as readonly string[]).includes(value);
}

export function landingPathFor(page: LandingPage): string {
  return `/dashboard/${page}`;
}

function readRaw(): string {
  if (typeof window === 'undefined') return SERVER_SNAPSHOT;
  try {
    return window.localStorage.getItem(STORAGE_KEY) ?? SERVER_SNAPSHOT;
  } catch {
    return SERVER_SNAPSHOT;
  }
}

export function subscribeDisplayPreferences(callback: () => void): () => void {
  listeners.add(callback);
  return () => {
    listeners.delete(callback);
  };
}

export function readDisplayPreferences(): DisplayPreferences {
  return parse(readRaw());
}

export function applyDensity(density: TableDensity): void {
  if (typeof document === 'undefined') return;
  document.documentElement.dataset.density = density;
}

export function saveDisplayPreferences(next: DisplayPreferences): void {
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  } catch {
    // storage may be disabled; the choice simply does not persist
  }
  document.cookie = `${LANDING_COOKIE}=${next.landingPage}; path=/; max-age=31536000; samesite=lax`;
  applyDensity(next.density);
  listeners.forEach((callback) => callback());
}

export function getServerSnapshot(): string {
  return SERVER_SNAPSHOT;
}

export function getSnapshot(): string {
  return readRaw();
}

export function deserializeDisplayPreferences(raw: string): DisplayPreferences {
  return parse(raw);
}
