'use client';

import { useEffect } from 'react';
import { applyDensity, readDisplayPreferences, subscribeDisplayPreferences } from '@/lib/display-preferences';

/**
 * Applies the stored table density before the first paint of the dashboard and keeps every open
 * tab in sync. Renders nothing: it only mirrors localStorage onto <html data-density>.
 */
export function DisplayPreferencesMount() {
  useEffect(() => {
    applyDensity(readDisplayPreferences().density);
    const onStorage = (event: StorageEvent) => {
      if (event.key === 'dsh.display') applyDensity(readDisplayPreferences().density);
    };
    window.addEventListener('storage', onStorage);
    const unsubscribe = subscribeDisplayPreferences(() => {
      applyDensity(readDisplayPreferences().density);
    });
    return () => {
      window.removeEventListener('storage', onStorage);
      unsubscribe();
    };
  }, []);

  return null;
}
