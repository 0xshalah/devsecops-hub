import { createBrowserClient } from '@insforge/sdk/ssr';

const baseUrl = (process.env.NEXT_PUBLIC_INSFORGE_URL ?? '').trim();
const anonKey = (process.env.NEXT_PUBLIC_INSFORGE_ANON_KEY ?? '').trim();

const hasRealInsforgeConfig =
  Boolean(baseUrl && anonKey) &&
  !baseUrl.toLowerCase().includes('placeholder') &&
  !baseUrl.toLowerCase().endsWith('.invalid') &&
  !anonKey.toLowerCase().startsWith('placeholder') &&
  !anonKey.toLowerCase().startsWith('ci-placeholder');

export const isInsforgeBrowserEnabled = hasRealInsforgeConfig;

/**
 * Optional browser-side InsForge client strictly scoped for SSR session introspection
 * and read-only Realtime subscriptions when InsForge is configured. Returns null in
 * zero-BaaS / self-hosted native mode so all flows stay functional without InsForge.
 */
export const insforge = hasRealInsforgeConfig
  ? createBrowserClient({
      baseUrl,
      anonKey,
      refreshUrl: '/api/auth/refresh'
    })
  : null;
