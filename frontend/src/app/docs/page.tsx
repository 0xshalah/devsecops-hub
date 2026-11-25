import { cookies, headers } from 'next/headers';
import type { Metadata } from 'next';
import { DEFAULT_ACCESS_TOKEN_COOKIE } from '@insforge/sdk/ssr';
import { DocsShell } from '@/components/docs/docs-shell';

export const metadata: Metadata = {
  title: 'Documentation | DevSecOps Hub',
  description:
    'Agent-native documentation for DevSecOps Hub: MCP server integration, fail-closed CI policy gates, SARIF 2.1.0, CycloneDX/SPDX SBOM, Cosign v3, and RBAC.'
};

async function resolveRequestOrigin(): Promise<string> {
  const hdrs = await headers();
  const forwardedHost = hdrs.get('x-forwarded-host')?.split(',')[0]?.trim();
  const host = forwardedHost || hdrs.get('host')?.trim();
  const forwardedProto = hdrs.get('x-forwarded-proto')?.split(',')[0]?.trim();
  if (host) {
    const proto = forwardedProto || (host.startsWith('localhost') || host.startsWith('127.0.0.1') ? 'http' : 'https');
    return `${proto}://${host}`;
  }
  return 'https://devsecops-hub-beta.vercel.app';
}

export default async function DocsIndexPage() {
  const [origin, cookieStore] = await Promise.all([resolveRequestOrigin(), cookies()]);
  const isAuthenticated = Boolean(cookieStore.get(DEFAULT_ACCESS_TOKEN_COOKIE)?.value);
  return <DocsShell activeSlug='introduction' origin={origin} isAuthenticated={isAuthenticated} />;
}
