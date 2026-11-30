import { cookies } from 'next/headers';
import { en } from './dictionaries/en';
import { id as idDict } from './dictionaries/id';
import {
  DEFAULT_LOCALE,
  LOCALE_COOKIE,
  format,
  normalizeLocale,
  type DictKey,
  type Locale,
  type Translator,
  type Vars
} from './config';

const DICTIONARIES = { en, id: idDict };

/** Read the visitor locale from the `dsh_locale` cookie (defaults to English). */
export async function getLocale(): Promise<Locale> {
  const cookieStore = await cookies();
  return normalizeLocale(cookieStore.get(LOCALE_COOKIE)?.value);
}

/** Translator for server components / server actions. */
export async function getServerT(): Promise<Translator> {
  const locale = await getLocale();
  return (key: DictKey, vars?: Vars) => {
    const dict = DICTIONARIES[locale] as Record<string, string>;
    const fallback = DICTIONARIES[DEFAULT_LOCALE] as Record<string, string>;
    return format(dict[key] ?? fallback[key] ?? key, vars);
  };
}
