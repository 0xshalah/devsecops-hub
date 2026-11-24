'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { insforge } from '@/lib/insforge';

export type RealtimeConnectionState = 'live' | 'reconnecting' | 'disconnected';

export interface ScanRunRealtimePayload {
  id: string;
  workspace_id: string;
  service_id: string;
  scanner_name: string;
  external_run_id: string;
  git_sha: string;
  status: string;
  policy_verdict: string | null;
  findings_summary?: { total?: number };
  sarif_archive_status: 'pending' | 'archived' | 'failed' | 'pruned';
  created_at?: string;
  updated_at?: string;
}

interface UseScanRunsRealtimeOptions {
  workspaceId?: string | null;
  onEvent?: (eventType: 'insert_scan_run' | 'update_scan_run', payload: ScanRunRealtimePayload) => void;
}

export function useScanRunsRealtime({ workspaceId, onEvent }: UseScanRunsRealtimeOptions) {
  const [status, setStatus] = useState<RealtimeConnectionState>('disconnected');
  const [retryNonce, setRetryNonce] = useState(0);
  const onEventRef = useRef(onEvent);

  useEffect(() => {
    onEventRef.current = onEvent;
  }, [onEvent]);

  const reconnect = useCallback(() => {
    setStatus('reconnecting');
    setRetryNonce((n) => n + 1);
  }, []);

  useEffect(() => {
    if (!workspaceId) {
      setStatus('disconnected');
      return;
    }

    const channel = `scan_runs:${workspaceId}`;
    let active = true;
    let subscribed = false;
    const rt = insforge.realtime as unknown as {
      connect: () => Promise<void>;
      subscribe: (ch: string) => Promise<{ ok?: boolean } | void>;
      unsubscribe: (ch: string) => void | Promise<void>;
      on: (event: string, cb: (payload: unknown) => void) => void;
      off: (event: string, cb: (payload: unknown) => void) => void;
    };

    const extract = (raw: unknown): ScanRunRealtimePayload | null => {
      if (!raw || typeof raw !== 'object') return null;
      const payload = ('payload' in raw && typeof (raw as { payload?: unknown }).payload === 'object'
        ? (raw as { payload: ScanRunRealtimePayload }).payload
        : raw) as ScanRunRealtimePayload;
      return payload?.id && payload.workspace_id === workspaceId ? payload : null;
    };

    const handleInsert = (raw: unknown) => {
      if (!active) return;
      const p = extract(raw);
      if (p) onEventRef.current?.('insert_scan_run', p);
    };

    const handleUpdate = (raw: unknown) => {
      if (!active) return;
      const p = extract(raw);
      if (p) onEventRef.current?.('update_scan_run', p);
    };

    const handleDisconnect = () => {
      if (active) setStatus('reconnecting');
    };

    const handleConnect = () => {
      if (active && subscribed) setStatus('live');
    };

    setStatus('reconnecting');

    (async () => {
      try {
        await rt.connect();
        if (!active) return;
        const sub = await rt.subscribe(channel);
        if (!active) {
          await Promise.resolve(rt.unsubscribe(channel)).catch(() => null);
          return;
        }
        if (sub && typeof sub === 'object' && 'ok' in sub && sub.ok === false) {
          setStatus('reconnecting');
          return;
        }
        subscribed = true;
        rt.on('insert_scan_run', handleInsert);
        rt.on('update_scan_run', handleUpdate);
        rt.on('disconnect', handleDisconnect);
        rt.on('connect', handleConnect);
        setStatus('live');
      } catch {
        if (active) setStatus('reconnecting');
      }
    })();

    return () => {
      active = false;
      try {
        rt.off('insert_scan_run', handleInsert);
        rt.off('update_scan_run', handleUpdate);
        rt.off('disconnect', handleDisconnect);
        rt.off('connect', handleConnect);
        if (subscribed) {
          void Promise.resolve(rt.unsubscribe(channel)).catch(() => null);
        }
      } catch {
        // Ignore cleanup errors on already-closed socket
      }
    };
  }, [workspaceId, retryNonce]);

  return { status, reconnect };
}
