'use client';

import { useCallback, useEffect, useRef } from 'react';
import {
  useRealtime,
  useRealtimeEvents,
  type RealtimeEventEnvelope
} from '@/components/realtime/realtime-provider';

export type RealtimeConnectionState =
  | 'live'
  | 'polling'
  | 'reconnecting'
  | 'offline'
  | 'paused'
  | 'disconnected';

export interface ScanRunRealtimePayload {
  id: string;
  workspace_id: string;
  service_id: string;
  service_name?: string;
  ci_build_id?: string | null;
  scanner_name: string;
  external_run_id: string;
  git_sha: string;
  branch?: string;
  status: string;
  policy_verdict: string | null;
  gate_decision?: string | null;
  findings_count?: number;
  findings_summary?: { total?: number };
  sarif_archive_status: 'pending' | 'archived' | 'failed' | 'pruned';
  created_at?: string;
  updated_at?: string;
}

interface UseScanRunsRealtimeOptions {
  workspaceId?: string | null;
  onEvent?: (
    eventType: 'insert_scan_run' | 'update_scan_run',
    payload: ScanRunRealtimePayload
  ) => void;
}

const SCAN_RUN_EVENTS = ['scan_run.created', 'scan_run.updated', 'scan_run.completed'] as const;

export function useScanRunsRealtime({ workspaceId, onEvent }: UseScanRunsRealtimeOptions) {
  const { transport, reconnect } = useRealtime();
  const onEventRef = useRef(onEvent);

  useEffect(() => {
    onEventRef.current = onEvent;
  }, [onEvent]);

  const handleEnvelope = useCallback(
    (evt: RealtimeEventEnvelope) => {
      if (!workspaceId || evt.workspace_id !== workspaceId) return;
      const p = evt.payload ?? {};
      const id = String(p.id ?? evt.resource_id ?? '');
      if (!id) return;
      const findingsCount = typeof p.findings_count === 'number' ? p.findings_count : undefined;
      const gateDecision = typeof p.gate_decision === 'string' ? p.gate_decision : null;
      const normalized: ScanRunRealtimePayload = {
        id,
        workspace_id: evt.workspace_id,
        service_id: String(p.service_id ?? ''),
        service_name: typeof p.service_name === 'string' ? p.service_name : undefined,
        ci_build_id: typeof p.ci_build_id === 'string' ? p.ci_build_id : null,
        scanner_name: String(p.scanner_name ?? 'sarif'),
        external_run_id: String(p.external_run_id ?? ''),
        git_sha: String(p.git_sha ?? ''),
        branch: typeof p.branch === 'string' ? p.branch : undefined,
        status: String(p.status ?? 'completed'),
        policy_verdict: gateDecision,
        gate_decision: gateDecision,
        findings_count: findingsCount,
        findings_summary: findingsCount !== undefined ? { total: findingsCount } : undefined,
        sarif_archive_status:
          (p.sarif_archive_status as ScanRunRealtimePayload['sarif_archive_status']) ?? 'pending',
        created_at: evt.created_at ?? undefined,
        updated_at: evt.created_at ?? undefined
      };
      const kind = evt.event_type === 'scan_run.created' ? 'insert_scan_run' : 'update_scan_run';
      onEventRef.current?.(kind, normalized);
    },
    [workspaceId]
  );

  useRealtimeEvents(SCAN_RUN_EVENTS, handleEnvelope);

  let status: RealtimeConnectionState = 'disconnected';
  if (workspaceId) {
    if (transport === 'live') status = 'live';
    else if (transport === 'polling') status = 'polling';
    else if (transport === 'connecting') status = 'reconnecting';
    else if (transport === 'paused') status = 'paused';
    else status = 'offline';
  }

  return { status, reconnect };
}
