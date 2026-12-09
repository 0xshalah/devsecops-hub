'use client';

import { useEffect, useRef } from 'react';
import { insforge } from '@/lib/insforge';

export interface RealtimeNotificationPing {
  id: string;
  workspace_id: string;
  event_type: string;
  severity: 'critical' | 'high' | 'warning' | 'info' | string;
  title?: string;
  action_url?: string | null;
  created_at?: string;
}

export function useNotificationsRealtime({
  workspaceId,
  onNotification,
  onResync
}: {
  workspaceId?: string | null;
  onNotification?: (ping: RealtimeNotificationPing) => void;
  onResync?: () => void;
}) {
  const onNotifRef = useRef(onNotification);
  const onResyncRef = useRef(onResync);

  useEffect(() => {
    onNotifRef.current = onNotification;
    onResyncRef.current = onResync;
  }, [onNotification, onResync]);

  useEffect(() => {
    if (!workspaceId) return;

    const channel = `workspace:${workspaceId}:notifications`;
    let active = true;
    let subscribed = false;

    const handleVisibility = () => {
      if (active && document.visibilityState === 'visible') {
        onResyncRef.current?.();
      }
    };

    document.addEventListener('visibilitychange', handleVisibility);

    if (!insforge) {
      return () => {
        active = false;
        document.removeEventListener('visibilitychange', handleVisibility);
      };
    }

    const rt = insforge.realtime as unknown as {
      connect: () => Promise<void>;
      subscribe: (ch: string) => Promise<{ ok?: boolean } | void>;
      unsubscribe: (ch: string) => void | Promise<void>;
      on: (event: string, cb: (payload: unknown) => void) => void;
      off: (event: string, cb: (payload: unknown) => void) => void;
    };

    const handleCreated = (raw: unknown) => {
      if (!active || !raw || typeof raw !== 'object') return;
      const payload = (
        'payload' in raw && typeof (raw as { payload?: unknown }).payload === 'object'
          ? (raw as { payload: RealtimeNotificationPing }).payload
          : raw
      ) as RealtimeNotificationPing;
      if (payload?.workspace_id === workspaceId) {
        onNotifRef.current?.(payload);
      }
    };

    const handleConnect = () => {
      if (active && subscribed) {
        onResyncRef.current?.();
      }
    };

    void (async () => {
      try {
        await rt.connect();
        if (!active) return;
        const sub = await rt.subscribe(channel);
        if (!active) {
          await Promise.resolve(rt.unsubscribe(channel)).catch(() => null);
          return;
        }
        if (sub && typeof sub === 'object' && 'ok' in sub && sub.ok === false) {
          return;
        }
        subscribed = true;
        rt.on('notification_created', handleCreated);
        rt.on('connect', handleConnect);
      } catch {
        // Realtime optional; REST resync keeps bell fresh
      }
    })();

    return () => {
      active = false;
      document.removeEventListener('visibilitychange', handleVisibility);
      try {
        rt.off('notification_created', handleCreated);
        rt.off('connect', handleConnect);
        if (subscribed) {
          void Promise.resolve(rt.unsubscribe(channel)).catch(() => null);
        }
      } catch {
        // Ignore cleanup errors on closed socket
      }
    };
  }, [workspaceId]);
}
