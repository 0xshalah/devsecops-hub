'use client';

import { useCallback, useEffect, useRef } from 'react';
import {
  useRealtime,
  useRealtimeEvents,
  type RealtimeEventEnvelope
} from '@/components/realtime/realtime-provider';

export interface RealtimeNotificationPing {
  id: string;
  workspace_id: string;
  event_type: string;
  severity: 'critical' | 'high' | 'warning' | 'info' | string;
  title?: string;
  body?: string;
  action_url?: string | null;
  created_at?: string;
}

const NOTIFICATION_EVENTS = ['notification.created'] as const;

export function useNotificationsRealtime({
  workspaceId,
  onNotification,
  onResync
}: {
  workspaceId?: string | null;
  onNotification?: (ping: RealtimeNotificationPing) => void;
  onResync?: () => void;
}) {
  const { transport } = useRealtime();
  const onNotifRef = useRef(onNotification);
  const onResyncRef = useRef(onResync);
  const prevTransportRef = useRef(transport);

  useEffect(() => {
    onNotifRef.current = onNotification;
    onResyncRef.current = onResync;
  }, [onNotification, onResync]);

  // Resync bell cleanly when transport recovers from offline/paused to live/polling
  useEffect(() => {
    const prev = prevTransportRef.current;
    prevTransportRef.current = transport;
    if ((prev === 'offline' || prev === 'paused') && (transport === 'live' || transport === 'polling')) {
      onResyncRef.current?.();
    }
  }, [transport]);

  const handleEvent = useCallback(
    (evt: RealtimeEventEnvelope) => {
      if (!workspaceId || evt.workspace_id !== workspaceId) return;
      const p = evt.payload ?? {};
      const ping: RealtimeNotificationPing = {
        id: String(p.id ?? evt.resource_id ?? evt.id),
        workspace_id: evt.workspace_id,
        event_type: String(p.event_type ?? 'notification'),
        severity: String(p.severity ?? 'info'),
        title: typeof p.title === 'string' ? p.title : undefined,
        body: typeof p.body === 'string' ? p.body : undefined,
        action_url: typeof p.action_url === 'string' ? p.action_url : null,
        created_at:
          typeof p.created_at === 'string' ? p.created_at : (evt.created_at ?? undefined)
      };
      onNotifRef.current?.(ping);
    },
    [workspaceId]
  );

  useRealtimeEvents(NOTIFICATION_EVENTS, handleEvent);
}
