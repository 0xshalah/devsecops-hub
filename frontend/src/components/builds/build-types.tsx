'use client';

import { Badge } from '@/components/ui/badge';
import { cn } from '@/lib/utils';

export type BuildStatus =
  | 'queued'
  | 'running'
  | 'success'
  | 'failure'
  | 'aborted'
  | 'unstable'
  | 'unknown';

export interface CIBuildStage {
  id: string;
  order: number;
  name: string;
  parent_name?: string | null;
  status: string;
  start_time_ms?: number | null;
  duration_ms?: number | null;
  pause_duration_ms?: number | null;
  error_message?: string | null;
}

export interface CIBuildArtifact {
  id: string;
  build_id: string;
  file_name: string;
  relative_path: string;
  size_bytes?: number | null;
  content_type?: string | null;
  created_at?: string | null;
}

export interface CIBuildLinkedScanRun {
  id: string;
  scanner_name: string;
  external_run_id: string;
  status: string;
  gate_decision?: string | null;
  findings_count: number;
  created_at?: string | null;
}

export interface CIBuildAuditEvent {
  id: string;
  action: string;
  actor_email?: string | null;
  metadata?: Record<string, unknown>;
  created_at?: string | null;
}

export interface CIBuildItem {
  id: string;
  workspace_id: string;
  service_id?: string | null;
  service_name?: string | null;
  connector_id?: string | null;
  trigger_id?: string | null;
  job_name: string;
  branch?: string | null;
  commit_sha?: string | null;
  queue_id?: string | null;
  queue_reason?: string | null;
  build_number?: number | null;
  status: BuildStatus | string;
  result?: string | null;
  duration_ms?: number | null;
  estimated_duration_ms?: number | null;
  queue_duration_ms?: number | null;
  started_at?: string | null;
  completed_at?: string | null;
  stages: CIBuildStage[];
  stage_updated_at?: string | null;
  wfapi_available?: boolean | null;
  log_bytes: number;
  log_truncated: boolean;
  last_polled_at?: string | null;
  last_error_sanitized?: string | null;
  triggered_by_email?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface CIBuildDetail extends CIBuildItem {
  artifacts: CIBuildArtifact[];
  linked_scan_runs: CIBuildLinkedScanRun[];
  audit_events: CIBuildAuditEvent[];
}

export interface CIBuildLogChunk {
  seq: number;
  start: number;
  text: string;
  next_start?: number;
}

export const TERMINAL_STATUSES = new Set(['success', 'failure', 'aborted', 'unstable', 'unknown']);

export function isTerminalBuildStatus(status: string | null | undefined): boolean {
  return TERMINAL_STATUSES.has(String(status || '').toLowerCase());
}

export function formatDurationMs(ms: number | null | undefined): string {
  if (ms == null || Number.isNaN(ms) || ms < 0) return '-';
  const totalSec = Math.floor(ms / 1000);
  const hrs = Math.floor(totalSec / 3600);
  const mins = Math.floor((totalSec % 3600) / 60);
  const secs = totalSec % 60;
  if (hrs > 0) {
    return `${hrs}h ${String(mins).padStart(2, '0')}m ${String(secs).padStart(2, '0')}s`;
  }
  if (mins > 0) {
    return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
  }
  return `${secs}s`;
}

export function formatBytes(bytes: number | null | undefined): string {
  if (bytes == null || bytes < 0) return '-';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

const STATUS_STYLE: Record<string, string> = {
  queued: 'border-amber-500/40 bg-amber-500/15 text-amber-300',
  running: 'border-sky-500/40 bg-sky-500/15 text-sky-300',
  success: 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300',
  failure: 'border-rose-500/40 bg-rose-500/15 text-rose-300',
  aborted: 'border-zinc-500/40 bg-zinc-500/15 text-zinc-300',
  unstable: 'border-amber-500/40 bg-amber-500/15 text-amber-300',
  skipped: 'border-zinc-500/30 bg-zinc-500/10 text-zinc-400',
  pending: 'border-zinc-500/30 bg-zinc-500/10 text-zinc-400',
  unknown: 'border-border bg-transparent text-muted-foreground'
};

export function BuildStatusBadge({ status, className }: { status: string; className?: string }) {
  const norm = String(status || 'unknown').toLowerCase();
  return (
    <Badge
      variant='outline'
      className={cn(
        'inline-flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-wider',
        STATUS_STYLE[norm] ?? STATUS_STYLE.unknown,
        className
      )}
    >
      {norm === 'running' && (
        <span className='relative flex h-2 w-2'>
          <span className='absolute inline-flex h-full w-full animate-ping rounded-full bg-sky-400 opacity-75' />
          <span className='relative inline-flex h-2 w-2 rounded-full bg-sky-400' />
        </span>
      )}
      {norm.toUpperCase()}
    </Badge>
  );
}
