'use client';

import { useSyncExternalStore } from 'react';
import {
  deserializeDisplayPreferences,
  getServerSnapshot,
  getSnapshot,
  subscribeDisplayPreferences,
  type DisplayPreferences
} from '@/lib/display-preferences';

/** Reads the browser-level display preferences without a hydration mismatch. */
export function useDisplayPreferences(): DisplayPreferences {
  const raw = useSyncExternalStore(subscribeDisplayPreferences, getSnapshot, getServerSnapshot);
  return deserializeDisplayPreferences(raw);
}
