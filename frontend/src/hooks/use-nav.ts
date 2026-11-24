'use client';

import { useMemo } from 'react';
import { usePermissions } from '@/lib/permissions';
import type { NavGroup, NavItem } from '@/types';

function filterItems(items: NavItem[], can: (perm?: string) => boolean): NavItem[] {
  return items
    .filter((item) => can(item.requiredPermission))
    .map((item) => ({
      ...item,
      items: item.items ? filterItems(item.items, can) : []
    }));
}

export function useFilteredNavGroups(groups: NavGroup[]): NavGroup[] {
  const { can } = usePermissions();
  return useMemo(
    () =>
      groups
        .map((group) => ({ ...group, items: filterItems(group.items, can) }))
        .filter((group) => group.items.length > 0),
    [groups, can]
  );
}
