'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { API_BASE, apiFetch } from '@/lib/auth-client';
import {
  type CIBuildArtifact,
  type CIBuildDetail,
  type CIBuildLogChunk,
  type CIBuildStage,
  isTerminalBuildStatus
} from '@/components/builds/build-types';

export type StreamMode = 'live' | 'polling' | 'reconnecting' | 'done';

export function useBuildStream(buildId: string) {
  const [build, setBuild] = useState<CIBuildDetail | null>(null);
  const [chunks, setChunks] = useState<CIBuildLogChunk[]>([]);
  const [streamMode, setStreamMode] = useState<StreamMode>('reconnecting');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const lastSeqRef = useRef(0);
  const terminalRef = useRef(false);
  const pollErrorsRef = useRef(0);

  const appendChunks = useCallback((incoming: CIBuildLogChunk[]) => {
    if (!incoming.length) return;
    setChunks((prev) => {
      const seen = new Set(prev.map((c) => c.seq));
      const next = [...prev];
      for (const item of incoming) {
        if (!seen.has(item.seq)) {
          next.push(item);
          seen.add(item.seq);
          if (item.seq > lastSeqRef.current) {
            lastSeqRef.current = item.seq;
          }
        }
      }
      return next.toSorted((a, b) => a.seq - b.seq);
    });
  }, []);

  const fetchSnapshotAndLogs = useCallback(async () => {
    try {
      const [detailRes, logRes] = await Promise.all([
        apiFetch(`/api/v1/ci/builds/${encodeURIComponent(buildId)}`),
        apiFetch(`/api/v1/ci/builds/${encodeURIComponent(buildId)}/log?after_seq=${lastSeqRef.current}`)
      ]);
      if (detailRes.status === 404) {
        setError('not_found');
        setLoading(false);
        return;
      }
      if (!detailRes.ok) {
        throw new Error(`HTTP ${detailRes.status}`);
      }
      const detail = (await detailRes.json()) as CIBuildDetail;
      setBuild(detail);
      setError(null);
      setLoading(false);
      pollErrorsRef.current = 0;

      if (logRes.ok) {
        const logData = (await logRes.json()) as { chunks?: CIBuildLogChunk[] };
        appendChunks(logData.chunks ?? []);
      }

      if (isTerminalBuildStatus(detail.status)) {
        terminalRef.current = true;
        setStreamMode('done');
      }
    } catch {
      pollErrorsRef.current += 1;
      setLoading(false);
      setError((prev) => prev ?? 'load_failed');
    }
  }, [buildId, appendChunks]);

  useEffect(() => {
    let active = true;
    let es: EventSource | null = null;
    let pollTimer: ReturnType<typeof setTimeout> | null = null;

    const schedulePoll = () => {
      if (!active || terminalRef.current) return;
      const hiddenMultiplier = document.visibilityState === 'hidden' ? 3 : 1;
      const delay = Math.min(15_000, 2000 * 2 ** Math.min(pollErrorsRef.current, 3)) * hiddenMultiplier;
      pollTimer = setTimeout(async () => {
        if (!active || terminalRef.current) return;
        await fetchSnapshotAndLogs();
        schedulePoll();
      }, delay);
    };

    const startPollingFallback = () => {
      if (!active || terminalRef.current) return;
      setStreamMode('polling');
      if (pollTimer) clearTimeout(pollTimer);
      schedulePoll();
    };

    const connectSse = () => {
      if (!active || terminalRef.current || typeof EventSource === 'undefined') {
        startPollingFallback();
        return;
      }
      const url = `${API_BASE}/api/v1/ci/builds/${encodeURIComponent(buildId)}/events?after_seq=${lastSeqRef.current}`;
      es = new EventSource(url, { withCredentials: true });

      es.addEventListener('snapshot', (evt) => {
        if (!active) return;
        try {
          const data = JSON.parse((evt as MessageEvent).data) as {
            build: CIBuildDetail;
            stages: CIBuildStage[];
            artifacts: CIBuildArtifact[];
          };
          setBuild((prev) => ({
            ...(prev ?? { artifacts: [], linked_scan_runs: [], audit_events: [] }),
            ...data.build,
            stages: data.stages ?? data.build.stages ?? [],
            artifacts: data.artifacts ?? prev?.artifacts ?? []
          }));
          setStreamMode(isTerminalBuildStatus(data.build.status) ? 'done' : 'live');
          if (isTerminalBuildStatus(data.build.status)) {
            terminalRef.current = true;
          }
          setLoading(false);
          setError(null);
        } catch {
          /* ignore malformed event */
        }
      });

      es.addEventListener('status', (evt) => {
        if (!active) return;
        try {
          const data = JSON.parse((evt as MessageEvent).data) as Partial<CIBuildDetail>;
          setBuild((prev) => (prev ? { ...prev, ...data } : prev));
        } catch {
          /* ignore */
        }
      });

      es.addEventListener('stage', (evt) => {
        if (!active) return;
        try {
          const data = JSON.parse((evt as MessageEvent).data) as {
            stages: CIBuildStage[];
            wfapi_available?: boolean;
          };
          setBuild((prev) =>
            prev
              ? {
                  ...prev,
                  stages: data.stages ?? prev.stages,
                  wfapi_available: data.wfapi_available ?? prev.wfapi_available
                }
              : prev
          );
        } catch {
          /* ignore */
        }
      });

      es.addEventListener('log', (evt) => {
        if (!active) return;
        try {
          const data = JSON.parse((evt as MessageEvent).data) as CIBuildLogChunk;
          appendChunks([data]);
        } catch {
          /* ignore */
        }
      });

      es.addEventListener('artifact', (evt) => {
        if (!active) return;
        try {
          const data = JSON.parse((evt as MessageEvent).data) as { artifacts: CIBuildArtifact[] };
          setBuild((prev) => (prev ? { ...prev, artifacts: data.artifacts ?? prev.artifacts } : prev));
        } catch {
          /* ignore */
        }
      });

      es.addEventListener('done', () => {
        if (!active) return;
        terminalRef.current = true;
        setStreamMode('done');
        es?.close();
        void fetchSnapshotAndLogs();
      });

      es.addEventListener('error', () => {
        if (!active || terminalRef.current) return;
        es?.close();
        es = null;
        setStreamMode('reconnecting');
        startPollingFallback();
      });
    };

    void Promise.resolve()
      .then(() => fetchSnapshotAndLogs())
      .then(() => {
        if (active && !terminalRef.current) {
          connectSse();
        }
      });

    const handleVisibility = () => {
      if (document.visibilityState === 'visible' && !terminalRef.current) {
        void fetchSnapshotAndLogs();
      }
    };
    document.addEventListener('visibilitychange', handleVisibility);

    return () => {
      active = false;
      es?.close();
      if (pollTimer) clearTimeout(pollTimer);
      document.removeEventListener('visibilitychange', handleVisibility);
    };
  }, [buildId, appendChunks, fetchSnapshotAndLogs]);

  return { build, chunks, streamMode, loading, error, reload: fetchSnapshotAndLogs };
}
