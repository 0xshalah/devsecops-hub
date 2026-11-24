import { createRefreshAuthRouter } from '@insforge/sdk/ssr';
import { getInsforgeConfig } from '@/lib/insforge-server';

const { baseUrl, anonKey } = getInsforgeConfig();

export const { POST } = createRefreshAuthRouter({
  baseUrl,
  anonKey
});
