import { cookies, headers } from 'next/headers';
import { notFound } from 'next/navigation';
import type { Metadata } from 'next';
import { DEFAULT_ACCESS_TOKEN_COOKIE } from '@insforge/sdk/ssr';
import { DocsShell } from '@/components/docs/docs-shell';
import { getDocsSections } from '@/lib/docs-content';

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

export async function generateMetadata({
  params
}: {
  params: Promise<{ slug: string }>;
}): Promise<Metadata> {
  const { slug } = await params;
  const match = getDocsSections('https://devsecops-hub-beta.vercel.app').find(
    (s) => s.slug === slug
  );
  if (!match) {
    return { title: 'Documentation | DevSecOps Hub' };
  }
  return {
    title: `${match.title} | DevSecOps Hub Docs`,
    description: match.summary
  };
}

export default async function DocsSectionPage({
  params
}: {
  params: Promise<{ slug: string }>;
}) {
  const [{ slug }, origin, cookieStore] = await Promise.all([
    params,
    resolveRequestOrigin(),
    cookies()
  ]);
  const sections = getDocsSections(origin);
  const matched = sections.find((s) => s.slug === slug);
  if (!matched) {
    notFound();
  }
  const isAuthenticated = Boolean(cookieStore.get(DEFAULT_ACCESS_TOKEN_COOKIE)?.value);
  return <DocsShell activeSlug={matched.slug} origin={origin} isAuthenticated={isAuthenticated} />;
}
