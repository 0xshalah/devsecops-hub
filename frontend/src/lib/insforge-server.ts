import 'server-only';
import { cookies } from 'next/headers';
import {
  createAuthActions,
  createServerClient,
  DEFAULT_ACCESS_TOKEN_COOKIE,
  DEFAULT_REFRESH_TOKEN_COOKIE
} from '@insforge/sdk/ssr';

export function getInsforgeConfig() {
  const baseUrl = process.env.NEXT_PUBLIC_INSFORGE_URL;
  const anonKey = process.env.NEXT_PUBLIC_INSFORGE_ANON_KEY;

  if (!baseUrl) {
    throw new Error('Missing NEXT_PUBLIC_INSFORGE_URL environment variable');
  }
  if (!anonKey) {
    throw new Error('Missing NEXT_PUBLIC_INSFORGE_ANON_KEY environment variable');
  }
  return { baseUrl, anonKey };
}

export async function getInsforgeServerClient() {
  const { baseUrl, anonKey } = getInsforgeConfig();
  const cookieStore = await cookies();
  return createServerClient({
    baseUrl,
    anonKey,
    cookies: cookieStore
  });
}

export async function getInsforgeAuthActions() {
  const { baseUrl, anonKey } = getInsforgeConfig();
  const cookieStore = await cookies();
  return createAuthActions({
    baseUrl,
    anonKey,
    cookies: cookieStore
  });
}

export async function getInsforgeAccessToken(): Promise<string | null> {
  const cookieStore = await cookies();
  return cookieStore.get(DEFAULT_ACCESS_TOKEN_COOKIE)?.value ?? null;
}

export async function hasInsforgeSessionCookie(): Promise<boolean> {
  const cookieStore = await cookies();
  return Boolean(
    cookieStore.get(DEFAULT_ACCESS_TOKEN_COOKIE)?.value ||
      cookieStore.get(DEFAULT_REFRESH_TOKEN_COOKIE)?.value
  );
}

export async function getCurrentInsforgeUser() {
  const client = await getInsforgeServerClient();
  const { data, error } = await client.auth.getCurrentUser();
  if (error || !data?.user) {
    return null;
  }
  return data.user;
}
