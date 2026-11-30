import { notFound } from 'next/navigation';
import type { Metadata } from 'next';
import { DocsShell } from '@/components/docs/docs-shell';
import { getDocsSections } from '@/lib/docs-content';

// Docs are static content: keep them prerendered even though the global 404 reads the locale cookie.
export const dynamic = 'force-static';

const DEFAULT_ORIGIN = process.env.NEXT_PUBLIC_APP_URL || 'https://devsecops-hub-beta.vercel.app';

export function generateStaticParams() {
  return getDocsSections(DEFAULT_ORIGIN).map((section) => ({ slug: section.slug }));
}

export async function generateMetadata({
  params
}: {
  params: Promise<{ slug: string }>;
}): Promise<Metadata> {
  const { slug } = await params;
  const match = getDocsSections(DEFAULT_ORIGIN).find((s) => s.slug === slug);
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
  const { slug } = await params;
  const sections = getDocsSections(DEFAULT_ORIGIN);
  const matched = sections.find((s) => s.slug === slug);
  if (!matched) {
    notFound();
  }
  return <DocsShell activeSlug={matched.slug} origin={DEFAULT_ORIGIN} isAuthenticated={false} />;
}
