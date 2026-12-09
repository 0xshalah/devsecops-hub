'use client';

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode
} from 'react';
import { usePermissions } from '@/lib/permissions';

export type RealtimeTransportState = 'connecting' | 'live' | 'polling' | 'offline' | 'paused';

export interface RealtimeEventEnvelope {
  id: string;
  sequence: number;
  workspace_id: string;
  event_type: string;
  resource_type: string;
  resource_id: string | null;
  payload: Record<string, unknown>;
  created_at: string | null;
}

type EventListener = (event: RealtimeEventEnvelope) => void;

interface RealtimeContextValue {
  transport: RealtimeTransportState;
  lastEventAt: number | null;
  lastSequence: number;
  reconnectAttempts: number;
  nextRetryInSec: number | null;
  recentEvents: RealtimeEventEnvelope[];
  subscribe: (eventTypes: readonly string[], listener: EventListener) => () => void;
  reconnect: () => void;
}

const DOMAIN_EVENT_TYPES = [
  'scan_run.created',
  'scan_run.updated',
  'scan_run.completed',
  'finding.created',
  'finding.updated',
  'finding.triaged',
  'notification.created',
  'service.created',
  'service.updated',
  'overview.changed',
  'build.queued',
  'build.started',
  'build.stage',
  'build.log',
  'build.completed',
  'build.stopped',
  'build.artifact'
] as const;

const BACKOFF_MS = [1000, 2000, 4000, 8000, 15000] as const;
const MAX_SSE_FAILURES_BEFORE_POLL = 3;
const POLL_INTERVAL_MS = 3000;
const SSE_RECOVERY_INTERVAL_MS = 30_000;
const RECENT_BUFFER_MAX = 100;
const SEEN_IDS_MAX = 500;

const RealtimeContext = createContext<RealtimeContextValue | null>(null);

export function RealtimeProvider({ children }: { children: ReactNode }) {
  const { me } = usePermissions();
  const workspaceId = me?.active_workspace?.id ?? null;

  const [transport, setTransport] = useState<RealtimeTransportState>('connecting');
  const [lastEventAt, setLastEventAt] = useState<number | null>(null);
  const [lastSequence, setLastSequence] = useState<number>(0);
  const [reconnectAttempts, setReconnectAttempts] = useState<number>(0);
  const [nextRetryInSec, setNextRetryInSec] = useState<number | null>(null);
  const [recentEvents, setRecentEvents] = useState<RealtimeEventEnvelope[]>([]);
  const [manualNonce, setManualNonce] = useState<number>(0);

  const listenersRef = useRef<Map<string, Set<EventListener>>>(new Map());
  const seenIdsRef = useRef<string[]>([]);
  const seenSetRef = useRef<Set<string>>(new Set());
  const lastSeqRef = useRef<number>(0);

  const dispatchEvent = useCallback((evt: RealtimeEventEnvelope) => {
    if (!evt?.id || seenSetRef.current.has(evt.id)) {
      return;
    }
    seenSetRef.current.add(evt.id);
    seenIdsRef.current.push(evt.id);
    if (seenIdsRef.current.length > SEEN_IDS_MAX) {
      const evicted = seenIdsRef.current.shift();
      if (evicted) seenSetRef.current.delete(evicted);
    }

    if (typeof evt.sequence === 'number' && evt.sequence > lastSeqRef.current) {
      lastSeqRef.current = evt.sequence;
      setLastSequence(evt.sequence);
    }
    setLastEventAt(Date.now());
    setRecentEvents((prev) => {
      const next = [...prev, evt];
      return next.length > RECENT_BUFFER_MAX ? next.slice(next.length - RECENT_BUFFER_MAX) : next;
    });

    const exact = listenersRef.current.get(evt.event_type);
    if (exact) {
      exact.forEach((fn) => fn(evt));
    }
    const wildcard = listenersRef.current.get('*');
    if (wildcard) {
      wildcard.forEach((fn) => fn(evt));
    }
  }, []);

  const subscribe = useCallback((eventTypes: readonly string[], listener: EventListener) => {
    const map = listenersRef.current;
    for (const type of eventTypes) {
      let bucket = map.get(type);
      if (!bucket) {
        bucket = new Set();
        map.set(type, bucket);
      }
      bucket.add(listener);
    }
    return () => {
      for (const type of eventTypes) {
        const bucket = map.get(type);
        if (!bucket) continue;
        bucket.delete(listener);
        if (bucket.size === 0) map.delete(type);
      }
    };
  }, []);

  const reconnect = useCallback(() => {
    setManualNonce((n) => n + 1);
  }, []);

  useEffect(() => {
    if (!workspaceId || typeof window === 'undefined') {
      return;
    }

    let cancelled = false;
    let source: EventSource | null = null;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    let pollTimer: ReturnType<typeof setTimeout> | null = null;
    let recoveryTimer: ReturnType<typeof setTimeout> | null = null;
    let sseFailures = 0;
    let pollFailures = 0;

    const clearTimers = () => {
      if (retryTimer) {
        clearTimeout(retryTimer);
        retryTimer = null;
      }
      if (pollTimer) {
        clearTimeout(pollTimer);
        pollTimer = null;
      }
      if (recoveryTimer) {
        clearTimeout(recoveryTimer);
        recoveryTimer = null;
      }
    };

    const closeSource = () => {
      if (source) {
        source.close();
        source = null;
      }
    };

    const runPollOnce = async () => {
      if (cancelled || document.visibilityState === 'hidden') return;
      try {
        const res = await fetch(
          `/api/realtime/poll?after_sequence=${lastSeqRef.current}&limit=100`,
          { cache: 'no-store' }
        );
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`);
        }
        const data = (await res.json()) as {
          items?: RealtimeEventEnvelope[];
          next_sequence?: number;
        };
        if (cancelled) return;
        pollFailures = 0;
        setTransport('polling');
        setNextRetryInSec(null);
        setLastEventAt(Date.now());
        if (typeof data.next_sequence === 'number' && data.next_sequence > lastSeqRef.current) {
          lastSeqRef.current = data.next_sequence;
          setLastSequence(data.next_sequence);
        }
        for (const item of data.items ?? []) {
          dispatchEvent(item);
        }
        pollTimer = setTimeout(() => void runPollOnce(), POLL_INTERVAL_MS);
      } catch {
        if (cancelled) return;
        pollFailures += 1;
        const delayMs = BACKOFF_MS[Math.min(pollFailures - 1, BACKOFF_MS.length - 1)];
        setTransport('offline');
        setReconnectAttempts(sseFailures + pollFailures);
        setNextRetryInSec(Math.ceil(delayMs / 1000));
        pollTimer = setTimeout(() => void runPollOnce(), delayMs);
      }
    };

    const startPollingFallback = () => {
      closeSource();
      clearTimers();
      void runPollOnce();
      recoveryTimer = setTimeout(() => {
        if (!cancelled && document.visibilityState === 'visible') {
          sseFailures = 0;
          connectSse();
        }
      }, SSE_RECOVERY_INTERVAL_MS);
    };

    const connectSse = () => {
      if (cancelled || document.visibilityState === 'hidden') return;
      clearTimers();
      closeSource();

      const cursorQuery = lastSeqRef.current > 0 ? `?after_sequence=${lastSeqRef.current}` : '';
      const es = new EventSource(`/api/realtime/stream${cursorQuery}`);
      source = es;

      es.addEventListener('ready', (ev) => {
        if (cancelled) return;
        sseFailures = 0;
        pollFailures = 0;
        setReconnectAttempts(0);
        setNextRetryInSec(null);
        setTransport('live');
        setLastEventAt(Date.now());
        try {
          const parsed = JSON.parse((ev as MessageEvent<string>).data) as { last_sequence?: number };
          if (typeof parsed.last_sequence === 'number' && parsed.last_sequence > lastSeqRef.current) {
            lastSeqRef.current = parsed.last_sequence;
            setLastSequence(parsed.last_sequence);
          }
        } catch {
          // ignore malformed ready payload
        }
      });

      es.addEventListener('heartbeat', () => {
        if (!cancelled) {
          setLastEventAt(Date.now());
        }
      });

      for (const evtType of DOMAIN_EVENT_TYPES) {
        es.addEventListener(evtType, (ev) => {
          if (cancelled) return;
          try {
            const parsed = JSON.parse((ev as MessageEvent<string>).data) as RealtimeEventEnvelope;
            if (parsed && parsed.workspace_id === workspaceId) {
              dispatchEvent(parsed);
            }
          } catch {
            // ignore malformed event JSON
          }
        });
      }

      es.onerror = () => {
        if (cancelled) return;
        closeSource();
        sseFailures += 1;
        setReconnectAttempts(sseFailures);
        if (sseFailures >= MAX_SSE_FAILURES_BEFORE_POLL) {
          startPollingFallback();
          return;
        }
        const delayMs = BACKOFF_MS[Math.min(sseFailures - 1, BACKOFF_MS.length - 1)];
        setTransport('connecting');
        setNextRetryInSec(Math.ceil(delayMs / 1000));
        retryTimer = setTimeout(connectSse, delayMs);
      };
    };

    const onVisibilityChange = () => {
      if (cancelled) return;
      if (document.visibilityState === 'hidden') {
        clearTimers();
        closeSource();
        setTransport('paused');
        setNextRetryInSec(null);
      } else {
        sseFailures = 0;
        pollFailures = 0;
        setTransport('connecting');
        connectSse();
      }
    };

    document.addEventListener('visibilitychange', onVisibilityChange);
    // Reset sequence only when workspace changes; defer initial connect out of effect body
    const initTimer = setTimeout(() => {
      if (!cancelled) {
        if (document.visibilityState === 'hidden') {
          setTransport('paused');
        } else {
          setTransport('connecting');
          connectSse();
        }
      }
    }, 0);

    return () => {
      cancelled = true;
      clearTimeout(initTimer);
      clearTimers();
      closeSource();
      document.removeEventListener('visibilitychange', onVisibilityChange);
    };
  }, [workspaceId, manualNonce, dispatchEvent]);

  const value = useMemo<RealtimeContextValue>(
    () => ({
      transport,
      lastEventAt,
      lastSequence,
      reconnectAttempts,
      nextRetryInSec,
      recentEvents,
      subscribe,
      reconnect
    }),
    [transport, lastEventAt, lastSequence, reconnectAttempts, nextRetryInSec, recentEvents, subscribe, reconnect]
  );

  return <RealtimeContext.Provider value={value}>{children}</RealtimeContext.Provider>;
}

export function useRealtime(): RealtimeContextValue {
  const ctx = useContext(RealtimeContext);
  if (!ctx) {
    return {
      transport: 'offline',
      lastEventAt: null,
      lastSequence: 0,
      reconnectAttempts: 0,
      nextRetryInSec: null,
      recentEvents: [],
      subscribe: () => () => undefined,
      reconnect: () => undefined
    };
  }
  return ctx;
}

export function useRealtimeEvents(
  eventTypes: readonly string[],
  onEvent: (event: RealtimeEventEnvelope) => void
) {
  const { subscribe } = useRealtime();
  const handlerRef = useRef(onEvent);
  const key = eventTypes.join(',');

  useEffect(() => {
    handlerRef.current = onEvent;
  }, [onEvent]);

  useEffect(() => {
    const types = key.split(',').filter(Boolean);
    if (types.length === 0) return;
    return subscribe(types, (evt) => handlerRef.current(evt));
  }, [subscribe, key]);
}
