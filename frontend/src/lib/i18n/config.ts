import { en } from './dictionaries/en';

export const LOCALES = ['en', 'id'] as const;
export type Locale = (typeof LOCALES)[number];

export const DEFAULT_LOCALE: Locale = 'en';
export const LOCALE_COOKIE = 'dsh_locale';

export type DictKey = keyof typeof en;
export type Vars = Record<string, string | number>;

export function normalizeLocale(value?: string | null): Locale {
  return value === 'id' ? 'id' : 'en';
}

export function format(template: string, vars?: Vars): string {
  if (!vars) return template;
  return template.replace(/\{(\w+)\}/g, (match, name: string) =>
    Object.prototype.hasOwnProperty.call(vars, name) ? String(vars[name]) : match
  );
}

export type Translator = (key: DictKey, vars?: Vars) => string;
