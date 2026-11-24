import { createBrowserClient } from '@insforge/sdk/ssr';

const baseUrl = process.env.NEXT_PUBLIC_INSFORGE_URL;
const anonKey = process.env.NEXT_PUBLIC_INSFORGE_ANON_KEY;

if (!baseUrl) {
  throw new Error('Missing NEXT_PUBLIC_INSFORGE_URL environment variable');
}

if (!anonKey) {
  throw new Error('Missing NEXT_PUBLIC_INSFORGE_ANON_KEY environment variable');
}

/**
 * Browser-side InsForge client strictly scoped for SSR session introspection
 * and future read-only Realtime subscriptions. All mutations and sensitive reads
 * MUST go through the FastAPI Security Control Plane via /api/backend/*.
 */
export const insforge = createBrowserClient({
  baseUrl,
  anonKey,
  refreshUrl: '/api/auth/refresh'
});
