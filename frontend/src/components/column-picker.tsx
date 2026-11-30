'use client';

import { useSyncExternalStore } from 'react';
import { IconColumns } from '@tabler/icons-react';

export type ColumnDef = { key: string; label: string };

// One listener set per storage key. localStorage stays the source of truth so two tables on the
// same page cannot fight over a single shared React state.
const listeners = new Map<string, Set<() => void>>();

function subscribe(key: string, callback: () => void) {
  const set = listeners.get(key) ?? new Set<() => void>();
  set.add(callback);
  listeners.set(key, set);
  return () => {
    set.delete(callback);
  };
}

function read(key: string): string {
  if (typeof window === 'undefined') return '[]';
  try {
    return window.localStorage.getItem(key) ?? '[]';
  } catch {
    return '[]';
  }
}

/**
 * Remembers which columns a user hid, per table, in localStorage.
 * Deliberately not a server setting: column taste is a device-level preference.
 */
export function useColumnVisibility(storageKey: string) {
  const raw = useSyncExternalStore(
    (callback) => subscribe(storageKey, callback),
    () => read(storageKey),
    () => '[]'
  );

  let hidden: string[] = [];
  try {
    const parsed = JSON.parse(raw);
    hidden = Array.isArray(parsed) ? (parsed as string[]) : [];
  } catch {
    hidden = [];
  }

  function toggle(key: string) {
    const next = hidden.includes(key) ? hidden.filter((item) => item !== key) : [...hidden, key];
    try {
      window.localStorage.setItem(storageKey, JSON.stringify(next));
    } catch {
      // storage may be disabled; the choice simply does not persist
    }
    listeners.get(storageKey)?.forEach((callback) => callback());
  }

  return { hidden, toggle, isVisible: (key: string) => !hidden.includes(key) };
}

export function ColumnPicker({
  columns,
  hidden,
  toggle,
  label
}: {
  columns: ColumnDef[];
  hidden: string[];
  toggle: (key: string) => void;
  label: string;
}) {
  return (
    <details className='relative'>
      <summary className='border-input bg-background inline-flex h-8 cursor-pointer list-none items-center gap-1.5 rounded-md border px-2 text-xs'>
        <IconColumns className='h-3.5 w-3.5' />
        {label}
      </summary>
      <div className='bg-popover absolute right-0 z-20 mt-1 w-48 rounded-md border p-2 shadow-md'>
        {columns.map((column) => (
          <label
            key={column.key}
            className='hover:bg-accent flex cursor-pointer items-center gap-2 rounded px-1 py-1 text-xs'
          >
            <input
              type='checkbox'
              className='size-3.5'
              checked={!hidden.includes(column.key)}
              onChange={() => toggle(column.key)}
            />
            {column.label}
          </label>
        ))}
      </div>
    </details>
  );
}
