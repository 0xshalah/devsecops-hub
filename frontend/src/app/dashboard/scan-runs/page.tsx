'use client';

import { useCallback, useEffect, useState } from 'react';
import PageContainer from '@/components/layout/page-container';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow
} from '@/components/ui/table';
import { type ScanRunRealtimePayload, useScanRunsRealtime } from '@/hooks/use-scan-runs-realtime';
import { apiFetch } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

interface ScanRunItem {
  id: string;
  service_id: string;
  service_name: string;
  scanner_name: string;
  external_run_id: string;
  branch: string;
  git_sha: string;
  status: string;
  gate_decision: string | null;
  findings_count: number;
  sarif_archive_status: 'pending' | 'archived' | 'failed' | 'pruned';
  sarif_size_bytes?: number | null;
  started_at?: string | null;
}

export default function ScanRunsPage() {
  const { me } = usePermissions();
  const workspaceId = me?.active_workspace?.id ?? null;
  const [runs, setRuns] = useState<ScanRunItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const fetchRuns = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch('/api/v1/scan-runs');
      if (res.ok) {
        const data = await res.json();
        setRuns(data.items ?? []);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchRuns();
  }, [fetchRuns, workspaceId]);

  const handleRealtimeEvent = useCallback(
    (_eventType: 'insert_scan_run' | 'update_scan_run', payload: ScanRunRealtimePayload) => {
      setRuns((prev) => {
        const existingIndex = prev.findIndex((r) => r.id === payload.id);
        const patched: ScanRunItem = {
          id: payload.id,
          service_id: payload.service_id,
          service_name: existingIndex >= 0 ? prev[existingIndex].service_name : payload.service_id.slice(0, 8),
          scanner_name: payload.scanner_name,
          external_run_id: payload.external_run_id,
          branch: existingIndex >= 0 ? prev[existingIndex].branch : 'main',
          git_sha: payload.git_sha,
          status: payload.status,
          gate_decision: payload.policy_verdict,
          findings_count: payload.findings_summary?.total ?? (existingIndex >= 0 ? prev[existingIndex].findings_count : 0),
          sarif_archive_status: payload.sarif_archive_status,
          started_at: payload.created_at ?? (existingIndex >= 0 ? prev[existingIndex].started_at : null)
        };
        if (existingIndex >= 0) {
          const next = [...prev];
          next[existingIndex] = { ...prev[existingIndex], ...patched };
          return next;
        }
        return [patched, ...prev];
      });
    },
    []
  );

  const { status: rtStatus, reconnect } = useScanRunsRealtime({
    workspaceId,
    onEvent: handleRealtimeEvent
  });

  async function handleDownloadSarif(run: ScanRunItem) {
    setDownloadingId(run.id);
    setNotice(null);
    try {
      const res = await apiFetch(`/api/v1/scan-runs/${run.id}/sarif`);
      if (!res.ok) {
        setNotice('SARIF archive is unavailable or has been pruned.');
        return;
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${run.scanner_name || 'sarif'}-${run.id}.sarif.gz`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } finally {
      setDownloadingId(null);
    }
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div>
            <h1 className='text-2xl font-semibold tracking-tight'>Scan Runs</h1>
            <p className='text-muted-foreground text-sm'>
              Live CI/CD security pipeline executions, Policy Gate verdicts, and archived SARIF bundles.
            </p>
          </div>
          <div className='flex items-center gap-2'>
            <Badge
              variant='outline'
              className={
                rtStatus === 'live'
                  ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
                  : 'border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-400'
              }
            >
              <span
                className={`mr-1.5 inline-block size-2 rounded-full ${
                  rtStatus === 'live' ? 'bg-emerald-500' : 'bg-amber-500'
                }`}
              />
              {rtStatus === 'live' ? 'Live' : 'Reconnecting'}
            </Badge>
            {rtStatus !== 'live' && (
              <Button size='sm' variant='outline' onClick={reconnect}>
                Reconnect
              </Button>
            )}
            <Button size='sm' variant='outline' onClick={() => void fetchRuns()} disabled={loading}>
              Refresh
            </Button>
          </div>
        </div>

        {notice && <p className='text-destructive rounded-md border px-3 py-2 text-sm'>{notice}</p>}

        <Card>
          <CardHeader>
            <CardTitle>Recent Pipeline Runs</CardTitle>
            <CardDescription>Updates stream automatically via read-only InsForge Realtime.</CardDescription>
          </CardHeader>
          <CardContent>
            {loading && runs.length === 0 ? (
              <p className='text-muted-foreground text-sm'>Loading scan runs...</p>
            ) : runs.length === 0 ? (
              <p className='text-muted-foreground text-sm'>No scan runs recorded yet.</p>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Service</TableHead>
                    <TableHead>Scanner</TableHead>
                    <TableHead>Branch / SHA</TableHead>
                    <TableHead>Verdict</TableHead>
                    <TableHead className='text-right'>Findings</TableHead>
                    <TableHead>SARIF Archive</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {runs.map((run) => (
                    <TableRow key={run.id}>
                      <TableCell className='font-medium'>{run.service_name}</TableCell>
                      <TableCell className='uppercase text-xs'>{run.scanner_name}</TableCell>
                      <TableCell className='font-mono text-xs'>
                        {run.branch} Â· {(run.git_sha || 'â€”').slice(0, 7)}
                      </TableCell>
                      <TableCell>
                        <Badge
                          variant={
                            run.gate_decision === 'FAIL'
                              ? 'destructive'
                              : run.gate_decision === 'WARN'
                                ? 'secondary'
                                : 'outline'
                          }
                        >
                          {run.gate_decision ?? run.status}
                        </Badge>
                      </TableCell>
                      <TableCell className='text-right tabular-nums'>{run.findings_count}</TableCell>
                      <TableCell>
                        {run.sarif_archive_status === 'archived' ? (
                          <Button
                            size='sm'
                            variant='outline'
                            disabled={downloadingId === run.id}
                            onClick={() => void handleDownloadSarif(run)}
                          >
                            {downloadingId === run.id ? 'Downloading...' : 'Download SARIF'}
                          </Button>
                        ) : run.sarif_archive_status === 'pruned' ? (
                          <Badge variant='secondary'>Pruned</Badge>
                        ) : run.sarif_archive_status === 'failed' ? (
                          <Badge variant='destructive'>Archive Failed</Badge>
                        ) : (
                          <Badge variant='outline'>Pending</Badge>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      </div>
    </PageContainer>
  );
}
