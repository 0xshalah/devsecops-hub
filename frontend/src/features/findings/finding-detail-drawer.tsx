'use client';

import { useEffect, useState } from 'react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Progress } from '@/components/ui/progress';
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet';
import { Textarea } from '@/components/ui/textarea';
import { usePermissions } from '@/lib/permissions';

export type FindingStatus = 'open' | 'in_progress' | 'resolved' | 'false_positive' | 'risk_accepted';

export interface AuditEntry {
  id: string;
  actor_id: string;
  actor_type: string;
  old_status: string;
  new_status: string;
  reason?: string | null;
  expires_at?: string | null;
  created_at: string;
}

export interface FindingItem {
  id: string;
  service_id: string;
  service_name: string;
  exposure: string;
  scanner_name: string;
  category: string;
  rule_id: string;
  title: string;
  file_path: string;
  start_line: number;
  snippet?: string;
  remediation_hint?: string;
  cve_id?: string | null;
  cwe_id?: string | null;
  owasp_category?: string | null;
  cvss_score: number;
  epss_score: number;
  is_kev: boolean;
  composite_risk_score: number;
  priority_band: string;
  status: FindingStatus;
  sla_due_at?: string | null;
  sla_overdue: boolean;
  risk_accepted_until?: string | null;
  triage_reason?: string | null;
  rbvm_breakdown?: {
    cvss_component: number;
    epss_component: number;
    kev_component: number;
    exposure_component: number;
  };
  audit_trail?: AuditEntry[];
}

interface Props {
  finding: FindingItem | null;
  maxAcceptanceDays?: number;
  onClose: () => void;
  onSubmitTriage: (findingId: string, payload: { status: FindingStatus; triage_reason: string; risk_accepted_until?: string }) => Promise<void>;
}

const STATUS_OPTIONS: { value: FindingStatus; label: string }[] = [
  { value: 'in_progress', label: 'In Progress' },
  { value: 'resolved', label: 'Resolved' },
  { value: 'false_positive', label: 'False Positive' },
  { value: 'risk_accepted', label: 'Accept Risk' },
  { value: 'open', label: 'Reopen' }
];

export function FindingDetailDrawer({ finding, maxAcceptanceDays = 90, onClose, onSubmitTriage }: Props) {
  const { can } = usePermissions();
  const canTriageFix = can('findings:triage_fix');
  const canTriageRisk = can('findings:triage_risk');
  const [status, setStatus] = useState<FindingStatus>('in_progress');
  const [reason, setReason] = useState('');
  const [expiresAt, setExpiresAt] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (finding) {
      setStatus(finding.status === 'open' ? 'in_progress' : finding.status);
      setReason(finding.triage_reason ?? '');
      setExpiresAt(finding.risk_accepted_until ? finding.risk_accepted_until.slice(0, 10) : '');
      setError(null);
    }
  }, [finding]);

  if (!finding) return null;

  const maxDate = new Date(Date.now() + maxAcceptanceDays * 86_400_000).toISOString().slice(0, 10);
  const minDate = new Date(Date.now() + 86_400_000).toISOString().slice(0, 10);
  const breakdown = finding.rbvm_breakdown ?? {
    cvss_component: Math.round((finding.cvss_score / 10) * 35),
    epss_component: Math.round(finding.epss_score * 30),
    kev_component: finding.is_kev ? 25 : 0,
    exposure_component: finding.exposure === 'internet_facing_prod' ? 15 : 11
  };

  async function handleSubmit() {
    if (!finding) return;
    if ((status === 'false_positive' || status === 'risk_accepted') && !reason.trim()) {
      setError('Reason is required for False Positive or Risk Accepted.');
      return;
    }
    if (status === 'risk_accepted' && !expiresAt) {
      setError('Expiration date is required when accepting risk.');
      return;
    }
    setError(null);
    setSaving(true);
    try {
      await onSubmitTriage(finding.id, {
        status,
        triage_reason: reason.trim(),
        risk_accepted_until: status === 'risk_accepted' ? new Date(`${expiresAt}T23:59:59Z`).toISOString() : undefined
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update triage status');
    } finally {
      setSaving(false);
    }
  }

  return (
    <Sheet open={Boolean(finding)} onOpenChange={(open) => !open && onClose()}>
      <SheetContent side='right' className='w-full overflow-y-auto sm:max-w-xl'>
        <SheetHeader className='space-y-2 border-b pb-4'>
          <div className='flex flex-wrap items-center gap-1.5'>
            <Badge variant={finding.is_kev ? 'destructive' : 'secondary'}>{finding.priority_band}</Badge>
            {finding.cve_id && <Badge variant='outline' className='font-mono'>{finding.cve_id}</Badge>}
            {finding.cwe_id && <Badge variant='outline' className='font-mono'>{finding.cwe_id}</Badge>}
            {finding.owasp_category && <Badge variant='outline'>{finding.owasp_category}</Badge>}
            <Badge variant={finding.sla_overdue ? 'destructive' : 'secondary'}>
              {finding.sla_overdue ? 'SLA Overdue' : finding.status}
            </Badge>
          </div>
          <SheetTitle className='text-left text-base'>{finding.title}</SheetTitle>
          <SheetDescription className='text-left font-mono text-xs'>
            {finding.service_name} ({finding.exposure}) Â· {finding.file_path}:{finding.start_line}
          </SheetDescription>
        </SheetHeader>

        <div className='space-y-6 py-4'>
          <section className='space-y-3'>
            <div className='flex items-center justify-between'>
              <h3 className='text-sm font-semibold'>Evidence & RBVM Risk Breakdown</h3>
              <span className='font-mono text-sm font-semibold tabular-nums'>
                Score {finding.composite_risk_score.toFixed(1)} / 100
              </span>
            </div>
            <div className='space-y-2 rounded-md border p-3 text-xs tabular-nums'>
              <div><div className='mb-1 flex justify-between'><span>CVSS ({finding.cvss_score})</span><span>{breakdown.cvss_component}/35</span></div><Progress value={(breakdown.cvss_component / 35) * 100} /></div>
              <div><div className='mb-1 flex justify-between'><span>FIRST EPSS ({(finding.epss_score * 100).toFixed(1)}%)</span><span>{breakdown.epss_component}/30</span></div><Progress value={(breakdown.epss_component / 30) * 100} /></div>
              <div><div className='mb-1 flex justify-between'><span>CISA KEV ({finding.is_kev ? 'Active' : 'No'})</span><span>{breakdown.kev_component}/25</span></div><Progress value={(breakdown.kev_component / 25) * 100} /></div>
              <div><div className='mb-1 flex justify-between'><span>Asset Exposure ({finding.exposure})</span><span>{breakdown.exposure_component}/15</span></div><Progress value={(breakdown.exposure_component / 15) * 100} /></div>
            </div>
            {finding.snippet && (
              <pre className='bg-muted overflow-x-auto rounded-md p-3 font-mono text-xs'>{finding.snippet}</pre>
            )}
            {finding.remediation_hint && (
              <div className='rounded-md border p-3 text-xs'>
                <div className='mb-1 font-semibold'>Remediation Guidance</div>
                <p className='text-muted-foreground'>{finding.remediation_hint}</p>
              </div>
            )}
          </section>

          <section className='space-y-3 border-t pt-4'>
            <div className='flex items-center justify-between'>
              <h3 className='text-sm font-semibold'>Triage Action</h3>
              {!canTriageFix && <Badge variant='outline'>Read-Only</Badge>}
            </div>
            {!canTriageFix ? (
              <p className='text-muted-foreground text-xs'>Your role has read-only access to findings.</p>
            ) : (<>
            <div className='flex flex-wrap gap-1.5'>
              {STATUS_OPTIONS.filter((opt) => (opt.value === 'false_positive' || opt.value === 'risk_accepted' ? canTriageRisk : true)).map((opt) => (
                <Button key={opt.value} size='sm' variant={status === opt.value ? 'default' : 'outline'} onClick={() => setStatus(opt.value)}>
                  {opt.label}
                </Button>
              ))}
            </div>
            <div className='space-y-1.5'>
              <Label htmlFor='triage-reason'>Reason {(status === 'false_positive' || status === 'risk_accepted') ? '(required)' : '(optional)'}</Label>
              <Textarea id='triage-reason' rows={2} value={reason} onChange={(e) => setReason(e.target.value)} placeholder='Document justification for audit trail...' />
            </div>
            {status === 'risk_accepted' && (
              <div className='space-y-1.5'>
                <Label htmlFor='triage-expiry'>Expires At (max {maxAcceptanceDays} days)</Label>
                <Input id='triage-expiry' type='date' min={minDate} max={maxDate} value={expiresAt} onChange={(e) => setExpiresAt(e.target.value)} />
              </div>
            )}
            {error && <p className='text-destructive text-xs'>{error}</p>}
            <Button onClick={handleSubmit} disabled={saving} className='w-full'>
              {saving ? 'Updating...' : 'Apply Triage Decision'}
            </Button>
            </>)} 
          </section>

          <section className='space-y-2 border-t pt-4'>
            <h3 className='text-sm font-semibold'>Activity & Audit Trail</h3>
            {(finding.audit_trail ?? []).length === 0 ? (
              <p className='text-muted-foreground text-xs'>No triage transitions recorded yet.</p>
            ) : (
              <div className='space-y-2'>
                {(finding.audit_trail ?? []).map((entry) => (
                  <div key={entry.id} className='rounded-md border p-2.5 text-xs'>
                    <div className='flex justify-between gap-2 font-medium'>
                      <span>{entry.actor_id} ({entry.actor_type})</span>
                      <span className='text-muted-foreground tabular-nums'>{entry.created_at.slice(0, 19).replace('T', ' ')}</span>
                    </div>
                    <div className='mt-0.5'>{entry.old_status} -&gt; <span className='font-semibold'>{entry.new_status}</span></div>
                    {entry.reason && <p className='text-muted-foreground mt-1'>{entry.reason}</p>}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      </SheetContent>
    </Sheet>
  );
}
