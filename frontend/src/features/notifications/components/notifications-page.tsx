'use client';

import { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { toast } from 'sonner';
import { Icons } from '@/components/icons';
import { useI18n } from '@/components/i18n/locale-provider';
import PageContainer from '@/components/layout/page-container';
import { Button } from '@/components/ui/button';
import { NotificationCard } from '@/components/ui/notification-card';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { apiFetch } from '@/lib/auth-client';
import type { DictKey } from '@/lib/i18n/config';

type TabKey = 'all' | 'unread' | 'read';

interface NotificationItem {
  id: string;
  event_type: string;
  severity: string;
  title: string;
  body: string;
  action_url: string | null;
  read_at: string | null;
  created_at: string | null;
}

const PAGE_LIMIT = 50;

const EVENT_TYPES: { value: string; labelKey: DictKey }[] = [
  { value: 'policy_gate_failed', labelKey: 'flex.notifications.policyGateFailed' },
  { value: 'kev_detected', labelKey: 'flex.notifications.kevDetected' },
  { value: 'sla_breach', labelKey: 'flex.notifications.slaBreach' },
  { value: 'scan_completed', labelKey: 'flex.notifications.scanCompleted' },
  { value: 'member_invited', labelKey: 'flex.notifications.memberInvited' },
  { value: 'role_changed', labelKey: 'flex.notifications.roleChanged' },
  { value: 'evidence_exported', labelKey: 'flex.notifications.evidenceExported' },
  { value: 'workspace_created', labelKey: 'flex.notifications.workspaceCreated' }
];

export default function NotificationsPage() {
  const { t } = useI18n();
  const router = useRouter();
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<TabKey>('all');
  const [eventType, setEventType] = useState('');

  const load = useCallback(
    async (nextTab: TabKey = tab, nextType: string = eventType) => {
      setLoading(true);
      const params = new URLSearchParams({ limit: String(PAGE_LIMIT) });
      if (nextTab === 'unread') params.set('unread_only', 'true');
      if (nextType) params.set('event_type', nextType);
      const res = await apiFetch(`/api/v1/notifications?${params.toString()}`).catch(() => null);
      if (res?.ok) {
        const body = await res.json();
        setItems(Array.isArray(body.items) ? body.items : []);
        setUnreadCount(Number(body.unread_count ?? 0));
      } else {
        toast.error(t('flex.notifications.error'));
      }
      setLoading(false);
    },
    [eventType, tab, t]
  );

  useEffect(() => {
    let cancelled = false;
    void apiFetch(`/api/v1/notifications?limit=${PAGE_LIMIT}`)
      .then(async (res) => {
        if (cancelled || !res.ok) return;
        const body = await res.json();
        if (!cancelled) {
          setItems(Array.isArray(body.items) ? body.items : []);
          setUnreadCount(Number(body.unread_count ?? 0));
        }
      })
      .catch(() => null)
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  function changeTab(next: TabKey) {
    setTab(next);
    void load(next, eventType);
  }

  function changeEventType(next: string) {
    setEventType(next);
    void load(tab, next);
  }

  async function markAsRead(id: string) {
    const target = items.find((item) => item.id === id);
    if (!target || target.read_at) return;
    setItems((prev) =>
      prev.map((item) => (item.id === id ? { ...item, read_at: new Date().toISOString() } : item))
    );
    setUnreadCount((count) => Math.max(0, count - 1));
    await apiFetch(`/api/v1/notifications/${id}/read`, { method: 'POST' }).catch(() => null);
  }

  async function markAllAsRead() {
    const res = await apiFetch('/api/v1/notifications/read-all', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({})
    }).catch(() => null);
    if (res?.ok) {
      setItems((prev) => prev.map((item) => ({ ...item, read_at: item.read_at ?? new Date().toISOString() })));
      setUnreadCount(0);
      toast.success(t('flex.notifications.markedAll'));
    } else {
      toast.error(t('flex.notifications.error'));
    }
  }

  async function clearRead() {
    const res = await apiFetch('/api/v1/notifications/bulk-delete', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ read_only: true })
    }).catch(() => null);
    if (res?.ok) {
      const body = await res.json().catch(() => null);
      toast.success(t('flex.notifications.cleared', { count: body?.count ?? readCount }));
      void load(tab, eventType);
    } else {
      toast.error(t('flex.notifications.error'));
    }
  }

  function openNotification(item: NotificationItem) {
    void markAsRead(item.id);
    if (item.action_url) router.push(item.action_url);
  }

  const readCount = items.filter((item) => item.read_at).length;

  const renderList = (list: NotificationItem[]) => {
    if (loading) {
      return (
        <div className='text-muted-foreground py-16 text-center text-sm'>
          {t('flex.notifications.loading')}
        </div>
      );
    }
    if (list.length === 0) {
      return (
        <div className='flex flex-col items-center justify-center py-16'>
          <Icons.notification className='text-muted-foreground/40 mb-3 h-10 w-10' />
          <p className='text-muted-foreground text-sm'>{t('flex.notifications.empty')}</p>
        </div>
      );
    }

    return (
      <div className='flex flex-col gap-2'>
        {list.map((notification) => (
          <NotificationCard
            key={notification.id}
            id={notification.id}
            title={notification.title}
            body={notification.body}
            status={notification.read_at ? 'read' : 'unread'}
            createdAt={notification.created_at ?? undefined}
            actions={
              notification.action_url
                ? [{ id: 'open', label: t('flex.notifications.open'), type: 'redirect', style: 'primary' }]
                : []
            }
            onMarkAsRead={(id) => void markAsRead(id)}
            onAction={() => openNotification(notification)}
          />
        ))}
      </div>
    );
  };

  return (
    <PageContainer
      pageTitle={t('flex.notifications.title')}
      pageDescription={t('flex.notifications.description')}
      pageHeaderAction={
        <div className='flex flex-wrap items-center gap-2'>
          {readCount > 0 && (
            <Button variant='outline' size='sm' onClick={() => void clearRead()}>
              {t('flex.notifications.clearRead')}
            </Button>
          )}
          {unreadCount > 0 && (
            <Button variant='outline' size='sm' onClick={() => void markAllAsRead()}>
              {t('flex.notifications.markAllRead')}
            </Button>
          )}
        </div>
      }
    >
      <div className='mb-4 flex flex-wrap items-center gap-2'>
        <select
          aria-label={t('flex.notifications.type')}
          value={eventType}
          onChange={(e) => changeEventType(e.target.value)}
          className='flex h-9 rounded-md border border-input bg-background px-3 py-1 text-sm'
        >
          <option value=''>{t('flex.notifications.allTypes')}</option>
          {EVENT_TYPES.map((event) => (
            <option key={event.value} value={event.value}>
              {t(event.labelKey)}
            </option>
          ))}
        </select>
        <span className='text-muted-foreground text-xs tabular-nums'>
          {t('flex.notifications.unreadBadge', { count: unreadCount })}
        </span>
      </div>

      <Tabs value={tab} onValueChange={(value) => changeTab(value as TabKey)}>
        <TabsList>
          <TabsTrigger value='all'>{t('flex.notifications.tab.all')}</TabsTrigger>
          <TabsTrigger value='unread'>{t('flex.notifications.tab.unread')} ({unreadCount})</TabsTrigger>
          <TabsTrigger value='read'>{t('flex.notifications.tab.read')} ({readCount})</TabsTrigger>
        </TabsList>
        <TabsContent value='all' className='mt-4'>
          {renderList(items)}
        </TabsContent>
        <TabsContent value='unread' className='mt-4'>
          {renderList(items)}
        </TabsContent>
        <TabsContent value='read' className='mt-4'>
          {renderList(items.filter((item) => item.read_at))}
        </TabsContent>
      </Tabs>
    </PageContainer>
  );
}
