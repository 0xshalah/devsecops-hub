'use client';

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  DEFAULT_LOCALE,
  LOCALE_COOKIE,
  format,
  normalizeLocale,
  type DictKey,
  type Locale,
  type Vars
} from '@/lib/i18n/config';
import { en } from '@/lib/i18n/dictionaries/en';
import { id as idDict } from '@/lib/i18n/dictionaries/id';

export type Dictionary = Record<string, string>;

const DICTIONARIES: Record<Locale, Dictionary> = { en, id: idDict };

type LocaleContextValue = {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  toggleLocale: () => void;
  t: (key: DictKey, vars?: Vars) => string;
};

const LocaleContext = createContext<LocaleContextValue | null>(null);

function translate(locale: Locale, key: DictKey, vars?: Vars): string {
  const dict = DICTIONARIES[locale];
  const template = dict[key as string] ?? DICTIONARIES[DEFAULT_LOCALE][key as string] ?? key;
  return format(template, vars);
}

export function LocaleProvider({
  initialLocale = DEFAULT_LOCALE,
  children
}: {
  initialLocale?: Locale;
  children: React.ReactNode;
}) {
  const router = useRouter();
  const [locale, setLocaleState] = useState<Locale>(() => normalizeLocale(initialLocale));

  useEffect(() => {
    document.documentElement.lang = locale;
  }, [locale]);

  const setLocale = useCallback(
    (next: Locale) => {
      const normalized = normalizeLocale(next);
      setLocaleState(normalized);
      document.cookie = `${LOCALE_COOKIE}=${normalized};path=/;max-age=31536000;samesite=lax`;
      // Refresh so server components (dashboard shell, metadata-derived copy) pick up the cookie.
      router.refresh();
    },
    [router]
  );

  const toggleLocale = useCallback(() => {
    setLocale(locale === 'id' ? 'en' : 'id');
  }, [locale, setLocale]);

  const value = useMemo<LocaleContextValue>(
    () => ({
      locale,
      setLocale,
      toggleLocale,
      t: (key: DictKey, vars?: Vars) => translate(locale, key, vars)
    }),
    [locale, setLocale, toggleLocale]
  );

  return <LocaleContext.Provider value={value}>{children}</LocaleContext.Provider>;
}

export function useI18n(): LocaleContextValue {
  const context = useContext(LocaleContext);
  if (!context) {
    throw new Error('useI18n must be used inside <LocaleProvider>');
  }
  return context;
}

/** Safe variant for components that may render outside the provider (auth shells, error boundaries). */
export function useOptionalI18n(): LocaleContextValue {
  const context = useContext(LocaleContext);
  if (context) return context;
  return {
    locale: DEFAULT_LOCALE,
    setLocale: () => {},
    toggleLocale: () => {},
    t: (key: DictKey, vars?: Vars) => translate(DEFAULT_LOCALE, key, vars)
  };
}
