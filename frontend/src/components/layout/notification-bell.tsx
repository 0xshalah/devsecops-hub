'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { IconCheck, IconChecks, IconTrash } from '@tabler/icons-react';
import { toast } from 'sonner';
import { Icons } from '@/components/icons';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { ScrollArea } from '@/components/ui/scroll-area';
import { useNotificationsRealtime, type RealtimeNotificationPing } from '@/hooks/use-notifications-realtime';
import { apiFetch, invalidateApiCache } from '@/lib/auth-client';
import { useI18n } from '@/components/i18n/locale-provider';
import { usePermissions } from '@/lib/permissions';
import { cn } from '@/lib/utils';
import type { Translator } from '@/lib/i18n/config';

export interface InAppNotificationItem {
  id: string;
  workspace_id: string;
  event_type: string;
  severity: 'critical' | 'high' | 'warning' | 'info' | string;
  title: string;
  body: string;
  action_url: string | null;
  read_at: string | null;
  created_at: string | null;
}

interface NotificationsResponse {
  items: InAppNotificationItem[];
  unread_count: number;
}

interface NotificationPrefs {
  enable_realtime_toasts: boolean;
  muted_event_types: string[];
}

const BROADCAST_CHANNEL = 'dsh-notifications';

function formatTimestampLabel(iso: string | null, referenceMs: number, t: Translator): string {
  if (!iso) return '';
  const parsed = Date.parse(iso);
  if (Number.isNaN(parsed)) return '';
  const diffMin = Math.max(0, Math.floor((referenceMs - parsed) / 60_000));
  if (diffMin < 1) return t('bell.justNow');
  if (diffMin < 60) return t('bell.minutesAgo', { count: diffMin });
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return t('bell.hoursAgo', { count: diffHr });
  return iso.slice(0, 10);
}

function severityBadgeClass(severity: string): string {
  switch (severity) {
    case 'critical':
      return 'border-rose-500/40 bg-rose-500/10 text-rose-500 dark:text-rose-300';
    case 'high':
      return 'border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-300';
    case 'warning':
      return 'border-yellow-500/40 bg-yellow-500/10 text-yellow-600 dark:text-yellow-300';
    default:
      return 'border-border bg-muted text-muted-foreground';
  }
}

export function NotificationBell() {
  const router = useRouter();
  const { me } = usePermissions();
  const { t } = useI18n();
  const workspaceId = me?.active_workspace?.id ?? null;
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<'all' | 'unread'>('all');
  const [items, setItems] = useState<InAppNotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loaded, setLoaded] = useState(false);
  const [referenceMs, setReferenceMs] = useState(0);
  const [prefs, setPrefs] = useState<NotificationPrefs>({ enable_realtime_toasts: true, muted_event_types: [] });
  const channelRef = useRef<BroadcastChannel | null>(null);

  const fetchNotifications = useCallback(async (forceFresh = false) => {
    if (!workspaceId) return;
    if (forceFresh) invalidateApiCache();
    const res = await apiFetch('/api/v1/notifications?limit=30', forceFresh ? { cache: 'no-store' } : {}).catch(() => null);
    if (res?.ok) {
      const body = (await res.json()) as NotificationsResponse;
      setItems(body.items ?? []);
      setUnreadCount(Number(body.unread_count ?? 0));
      setReferenceMs(Date.now());
    }
    setLoaded(true);
  }, [workspaceId]);

  useEffect(() => {
    if (!workspaceId) return;
    let cancelled = false;
    async function init() {
      const [notifRes, prefsRes] = await Promise.all([
        apiFetch('/api/v1/notifications?limit=30').catch(() => null),
        apiFetch('/api/v1/notifications/preferences').catch(() => null)
      ]);
      if (cancelled) return;
      if (notifRes?.ok) {
        const body = (await notifRes.json()) as NotificationsResponse;
        if (!cancelled) {
          setItems(body.items ?? []);
          setUnreadCount(Number(body.unread_count ?? 0));
          setReferenceMs(Date.now());
        }
      }
      if (prefsRes?.ok) {
        const pBody = (await prefsRes.json()) as NotificationPrefs;
        if (!cancelled) setPrefs(pBody);
      }
      if (!cancelled) setLoaded(true);
    }
    void init();
    return () => {
      cancelled = true;
    };
  }, [workspaceId]);

  useEffect(() => {
    if (typeof window === 'undefined' || !('BroadcastChannel' in window)) return;
    const ch = new BroadcastChannel(BROADCAST_CHANNEL);
    channelRef.current = ch;
    const onMessage = (ev: MessageEvent<{ type?: string; workspaceId?: string }>) => {
      if (ev.data?.workspaceId === workspaceId) {
        void fetchNotifications(true);
      }
    };
    ch.addEventListener('message', onMessage);
    return () => {
      ch.removeEventListener('message', onMessage);
      ch.close();
      channelRef.current = null;
    };
  }, [workspaceId, fetchNotifications]);

  const broadcastSync = useCallback(() => {
    if (workspaceId) {
      channelRef.current?.postMessage({ type: 'sync', workspaceId });
    }
  }, [workspaceId]);

  const handleRealtimePing = useCallback(
    (ping: RealtimeNotificationPing) => {
      void fetchNotifications(true);
      const isMuted = prefs.muted_event_types.includes(ping.event_type);
      if (
        prefs.enable_realtime_toasts &&
        !isMuted &&
        (ping.severity === 'critical' || ping.severity === 'high')
      ) {
        const label = ping.title || t('bell.newAlert');
        if (ping.severity === 'critical') {
          toast.error(label);
        } else {
          toast.warning(label);
        }
      }
    },
    [fetchNotifications, prefs.enable_realtime_toasts, prefs.muted_event_types, t]
  );

  useNotificationsRealtime({
    workspaceId,
    onNotification: handleRealtimePing,
    onResync: () => void fetchNotifications(true)
  });

  async function handleItemClick(item: InAppNotificationItem) {
    if (!item.read_at) {
      setItems((prev) =>
        prev.map((n) => (n.id === item.id ? { ...n, read_at: new Date().toISOString() } : n))
      );
      setUnreadCount((c) => Math.max(0, c - 1));
      await apiFetch(`/api/v1/notifications/${item.id}/read`, { method: 'POST' }).catch(() => null);
      broadcastSync();
    }
    if (item.action_url) {
      setOpen(false);
      router.push(item.action_url);
    }
  }

  async function handleMarkAllRead() {
    const latestCreatedAt = items[0]?.created_at ?? null;
    setItems((prev) => prev.map((n) => ({ ...n, read_at: n.read_at ?? new Date().toISOString() })));
    setUnreadCount(0);
    await apiFetch('/api/v1/notifications/read-all', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(latestCreatedAt ? { up_to: latestCreatedAt } : {})
    }).catch(() => null);
    broadcastSync();
  }

  async function handleDelete(e: React.MouseEvent, item: InAppNotificationItem) {
    e.stopPropagation();
    setItems((prev) => prev.filter((n) => n.id !== item.id));
    if (!item.read_at) {
      setUnreadCount((c) => Math.max(0, c - 1));
    }
    await apiFetch(`/api/v1/notifications/${item.id}`, { method: 'DELETE' }).catch(() => null);
    broadcastSync();
  }

  const visibleItems = tab === 'unread' ? items.filter((n) => !n.read_at) : items;
  const badgeLabel = unreadCount >= 100 ? '99+' : String(unreadCount);
  const ariaText =
    unreadCount > 0 ? t('bell.unreadAria', { count: badgeLabel }) : t('bell.title');

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger
        render={
          <Button
            variant='ghost'
            size='icon'
            data-tour='notification-bell'
            className='text-muted-foreground hover:text-foreground relative'
            aria-label={ariaText}
          />
        }
      >
        <Icons.notification />
        {unreadCount > 0 && (
          <span className='bg-destructive ring-background absolute -top-0.5 -right-0.5 flex h-4 min-w-4 items-center justify-center rounded-full px-1 text-[10px] font-semibold text-white tabular-nums ring-2'>
            {badgeLabel}
          </span>
        )}
      </PopoverTrigger>
      <PopoverContent align='end' className='w-[calc(100vw-2rem)] p-0 sm:w-[390px]' sideOffset={8}>
        <div className='flex items-center justify-between border-b px-3 py-2.5'>
          <div className='flex items-center gap-2'>
            <h4 className='text-sm font-semibold'>{t('bell.title')}</h4>
            {unreadCount > 0 && (
              <Badge variant='secondary' className='h-5 px-1.5 text-[11px] tabular-nums'>
                {t('bell.unreadBadge', { count: badgeLabel })}
              </Badge>
            )}
          </div>
          {unreadCount > 0 && (
            <Button
              type='button'
              variant='ghost'
              size='sm'
              className='text-muted-foreground hover:text-foreground h-7 gap-1 px-2 text-xs'
              onClick={() => void handleMarkAllRead()}
            >
              <IconChecks className='h-3.5 w-3.5' />
              <span>{t('bell.markAllRead')}</span>
            </Button>
          )}
        </div>

        <div className='flex items-center gap-1 border-b px-3 py-1.5'>
          {(['all', 'unread'] as const).map((tabKey) => (
            <button
              key={tabKey}
              type='button'
              onClick={() => setTab(tabKey)}
              className={cn(
                'cursor-pointer rounded-md px-2.5 py-1 text-xs font-medium capitalize transition-colors',
                tab === tabKey
                  ? 'bg-accent text-accent-foreground'
                  : 'text-muted-foreground hover:text-foreground'
              )}
            >
              {tabKey === 'all' ? t('bell.tab.all') : t('bell.tab.unread')}
            </button>
          ))}
        </div>

        <ScrollArea className='max-h-[380px]'>
          {!loaded ? (
            <div className='text-muted-foreground py-10 text-center text-sm'>
              {t('bell.loading')}
            </div>
          ) : visibleItems.length === 0 ? (
            <div className='flex flex-col items-center justify-center gap-2 py-12 text-center'>
              <div className='bg-muted flex size-9 items-center justify-center rounded-full'>
                <IconCheck className='text-muted-foreground size-4' />
              </div>
              <p className='text-sm font-medium'>{t('bell.emptyTitle')}</p>
              <p className='text-muted-foreground max-w-[240px] text-xs'>
                {tab === 'unread' ? t('bell.emptyUnread') : t('bell.emptyAll')}
              </p>
            </div>
          ) : (
            <div className='flex flex-col divide-y'>
              {visibleItems.map((item) => {
                const isUnread = !item.read_at;
                return (
                  <div
                    key={item.id}
                    role='button'
                    tabIndex={0}
                    onClick={() => void handleItemClick(item)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        void handleItemClick(item);
                      }
                    }}
                    className={cn(
                      'hover:bg-muted/50 group flex cursor-pointer items-start justify-between gap-2.5 px-3 py-2.5 text-left transition-colors',
                      isUnread && 'bg-primary/[0.03]'
                    )}
                  >
                    <div className='min-w-0 flex-1 space-y-1'>
                      <div className='flex items-center gap-1.5'>
                        {isUnread && (
                          <span className='bg-primary h-1.5 w-1.5 shrink-0 rounded-full' aria-hidden />
                        )}
                        <span className='truncate text-xs font-semibold'>{item.title}</span>
                      </div>
                      {item.body && (
                        <p className='text-muted-foreground line-clamp-2 text-xs leading-relaxed'>
                          {item.body}
                        </p>
                      )}
                      <div className='flex items-center gap-2 pt-0.5'>
                        <Badge
                          variant='outline'
                          className={cn('h-4 px-1.5 text-[10px] capitalize', severityBadgeClass(item.severity))}
                        >
                          {item.severity}
                        </Badge>
                        <span className='text-muted-foreground text-[11px] tabular-nums'>
                          {formatTimestampLabel(item.created_at, referenceMs, t)}
                        </span>
                      </div>
                    </div>
                    <button
                      type='button'
                      aria-label={t('bell.dismiss')}
                      onClick={(e) => void handleDelete(e, item)}
                      className='text-muted-foreground hover:text-destructive mt-0.5 cursor-pointer rounded p-1 opacity-0 transition-opacity group-hover:opacity-100 focus:opacity-100'
                    >
                      <IconTrash className='h-3.5 w-3.5' />
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </ScrollArea>
      </PopoverContent>
    </Popover>
  );
}
