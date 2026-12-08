import type { DocGroup, DocStatus } from './manifest';

export type DocCalloutKind = 'note' | 'tip' | 'important' | 'warning' | 'caution';

export type DocBlock =
  | { type: 'paragraph'; text: string }
  | { type: 'subheading'; text: string }
  | { type: 'list'; ordered: boolean; items: string[] }
  | { type: 'table'; headers: string[]; rows: string[][] }
  | { type: 'code'; label: string; language: string; code: string }
  | { type: 'callout'; kind: DocCalloutKind; text: string };

export interface DocSubsection {
  id: string;
  heading: string;
  blocks: DocBlock[];
}

export interface DocPageData {
  slug: string;
  group: DocGroup;
  order: number;
  status: DocStatus;
  owner: string;
  audience: string;
  title: string;
  shortTitle: string;
  summary: string;
  lastVerifiedCommit: string;
  evidence: string[];
  showAgentCard?: boolean;
  subsections: DocSubsection[];
  rawMarkdown: string;
}

export interface DocsBundleLocalePair {
  en: DocPageData;
  id?: DocPageData;
}

export interface DocsBundle {
  version: number;
  pages: Record<string, DocsBundleLocalePair>;
}
