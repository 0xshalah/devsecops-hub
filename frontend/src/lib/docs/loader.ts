import rawBundle from './docs-bundle.json';
import { DOCS_MANIFEST, DOC_GROUPS, type DocGroup } from './manifest';
import type { DocBlock, DocPageData, DocsBundle, DocSubsection } from './types';
import type { Locale } from '@/lib/i18n/config';

const bundle = rawBundle as unknown as DocsBundle;

export function resolveMcpHttpUrl(origin: string): string {
  const clean = origin.replace(/\/$/, '');
  if (clean.includes('localhost') || clean.includes('127.0.0.1')) {
    return 'http://127.0.0.1:8001/mcp';
  }
  return `${clean}/mcp`;
}

function interpolate(text: string, origin: string, mcpUrl: string): string {
  return text.replaceAll('{{ORIGIN}}', origin).replaceAll('{{MCP_URL}}', mcpUrl);
}

function hydrateBlock(block: DocBlock, origin: string, mcpUrl: string): DocBlock {
  switch (block.type) {
    case 'paragraph':
    case 'subheading':
      return { ...block, text: interpolate(block.text, origin, mcpUrl) };
    case 'callout':
      return { ...block, text: interpolate(block.text, origin, mcpUrl) };
    case 'list':
      return { ...block, items: block.items.map((item) => interpolate(item, origin, mcpUrl)) };
    case 'table':
      return {
        ...block,
        headers: block.headers.map((h) => interpolate(h, origin, mcpUrl)),
        rows: block.rows.map((row) => row.map((cell) => interpolate(cell, origin, mcpUrl)))
      };
    case 'code':
      return {
        ...block,
        label: interpolate(block.label, origin, mcpUrl),
        code: interpolate(block.code, origin, mcpUrl)
      };
  }
}

function hydrateSubsection(sub: DocSubsection, origin: string, mcpUrl: string): DocSubsection {
  return {
    ...sub,
    blocks: sub.blocks.map((b) => hydrateBlock(b, origin, mcpUrl))
  };
}

function hydratePage(page: DocPageData, origin: string): DocPageData {
  const cleanOrigin = origin.replace(/\/$/, '');
  const mcpUrl = resolveMcpHttpUrl(cleanOrigin);
  return {
    ...page,
    summary: interpolate(page.summary, cleanOrigin, mcpUrl),
    subsections: page.subsections.map((sub) => hydrateSubsection(sub, cleanOrigin, mcpUrl)),
    rawMarkdown: interpolate(page.rawMarkdown, cleanOrigin, mcpUrl)
  };
}

export function getDocsPages(locale: Locale, origin: string): DocPageData[] {
  return DOCS_MANIFEST.map((entry) => {
    const pair = bundle.pages[entry.slug];
    const selected = locale === 'id' && pair?.id ? pair.id : pair.en;
    return hydratePage(selected, origin);
  });
}

export function getDocPage(slug: string, locale: Locale, origin: string): DocPageData | null {
  const pair = bundle.pages[slug];
  if (!pair) return null;
  const selected = locale === 'id' && pair.id ? pair.id : pair.en;
  return hydratePage(selected, origin);
}

export function getDocManifestSlugs(): string[] {
  return DOCS_MANIFEST.map((entry) => entry.slug);
}

export function groupDocsPages(pages: DocPageData[]): Array<{ group: DocGroup; items: DocPageData[] }> {
  return DOC_GROUPS.map((group) => ({
    group,
    items: pages.filter((p) => p.group === group)
  })).filter((g) => g.items.length > 0);
}
