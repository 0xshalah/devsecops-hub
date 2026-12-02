'use client';

import { useEffect, useState } from 'react';
import { useI18n } from '@/components/i18n/locale-provider';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Progress } from '@/components/ui/progress';
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet';
import { Textarea } from '@/components/ui/textarea';
import type { DictKey } from '@/lib/i18n/config';
import { apiFetch } from '@/lib/auth-client';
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
  assigned_to?: string | null;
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
  onSubmitTriage: (findingId: string, payload: { status: FindingStatus; triage_reason: string; risk_accepted_until?: string; assigned_to?: string }) => Promise<void>;
}

const STATUS_OPTIONS: { value: FindingStatus; labelKey: DictKey }[] = [
  { value: 'in_progress', labelKey: 'pagesA.drawer.status.inProgress' },
  { value: 'resolved', labelKey: 'pagesA.drawer.status.resolved' },
  { value: 'false_positive', labelKey: 'pagesA.drawer.status.falsePositive' },
  { value: 'risk_accepted', labelKey: 'pagesA.drawer.status.acceptRisk' },
  { value: 'open', labelKey: 'pagesA.drawer.status.reopen' }
];

export function FindingDetailDrawer({ finding, maxAcceptanceDays = 90, onClose, onSubmitTriage }: Props) {
  const { t } = useI18n();
  const { can } = usePermissions();
  const canTriageFix = can('findings:triage_fix');
  const canTriageRisk = can('findings:triage_risk');
  // The parent remounts the drawer with key={finding.id}, so the draft state below is seeded
  // exactly once per finding. Keeping it out of an effect avoids a second render on every open.
  const [status, setStatus] = useState<FindingStatus>(() =>
    finding ? (finding.status === 'open' ? 'in_progress' : finding.status) : 'in_progress'
  );
  const [reason, setReason] = useState(() => finding?.triage_reason ?? '');
  const [expiresAt, setExpiresAt] = useState(() =>
    finding?.risk_accepted_until ? finding.risk_accepted_until.slice(0, 10) : ''
  );
  const [assignedTo, setAssignedTo] = useState(() => finding?.assigned_to ?? '');
  const [members, setMembers] = useState<Array<{ user_id: string; email: string | null }>>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    void apiFetch('/api/v1/members')
      .then(async (res) => {
        if (!active || !res.ok) return;
        const body = await res.json();
        if (active) {
          setMembers(
            (Array.isArray(body.items) ? body.items : []).map((item: { user_id: string; email?: string | null }) => ({
              user_id: item.user_id,
              email: item.email ?? null
            }))
          );
        }
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  if (!finding) return null;

  // oxlint-disable-next-line react/purity -- wall-clock bounds for the risk-acceptance date input
  const maxDate = new Date(Date.now() + maxAcceptanceDays * 86_400_000).toISOString().slice(0, 10);
  // oxlint-disable-next-line react/purity -- wall-clock bounds for the risk-acceptance date input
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
      setError(t('pagesA.drawer.error.reasonRequired'));
      return;
    }
    if (status === 'risk_accepted' && !expiresAt) {
      setError(t('pagesA.drawer.error.expiryRequired'));
      return;
    }
    setError(null);
    setSaving(true);
    try {
      await onSubmitTriage(finding.id, {
        status,
        triage_reason: reason.trim(),
        risk_accepted_until: status === 'risk_accepted' ? new Date(`${expiresAt}T23:59:59Z`).toISOString() : undefined,
        assigned_to: assignedTo || undefined
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : t('pagesA.drawer.error.updateFailed'));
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
              {finding.sla_overdue ? t('pagesA.drawer.slaOverdue') : finding.status}
            </Badge>
          </div>
          <SheetTitle className='text-left text-base'>{finding.title}</SheetTitle>
          <SheetDescription className='text-left font-mono text-xs'>
            {finding.service_name} ({finding.exposure}) · {finding.file_path}:{finding.start_line}
          </SheetDescription>
        </SheetHeader>

        <div className='space-y-6 py-4'>
          <section className='space-y-3'>
            <div className='flex items-center justify-between'>
              <h3 className='text-sm font-semibold'>{t('pagesA.drawer.section.evidence')}</h3>
              <span className='font-mono text-sm font-semibold tabular-nums'>
                {t('pagesA.drawer.score', { score: finding.composite_risk_score.toFixed(1) })}
              </span>
            </div>
            <div className='space-y-2 rounded-md border p-3 text-xs tabular-nums'>
              <div><div className='mb-1 flex justify-between'><span>{t('pagesA.drawer.rbvm.cvss', { score: finding.cvss_score })}</span><span>{breakdown.cvss_component}/35</span></div><Progress value={(breakdown.cvss_component / 35) * 100} /></div>
              <div><div className='mb-1 flex justify-between'><span>{t('pagesA.drawer.rbvm.epss', { pct: (finding.epss_score * 100).toFixed(1) })}</span><span>{breakdown.epss_component}/30</span></div><Progress value={(breakdown.epss_component / 30) * 100} /></div>
              <div><div className='mb-1 flex justify-between'><span>{t('pagesA.drawer.rbvm.kev', { state: finding.is_kev ? t('pagesA.drawer.kev.active') : t('pagesA.drawer.kev.inactive') })}</span><span>{breakdown.kev_component}/25</span></div><Progress value={(breakdown.kev_component / 25) * 100} /></div>
              <div><div className='mb-1 flex justify-between'><span>{t('pagesA.drawer.rbvm.assetExposure', { value: finding.exposure })}</span><span>{breakdown.exposure_component}/15</span></div><Progress value={(breakdown.exposure_component / 15) * 100} /></div>
            </div>
            {finding.snippet && (
              <pre className='bg-muted overflow-x-auto rounded-md p-3 font-mono text-xs'>{finding.snippet}</pre>
            )}
            {finding.remediation_hint && (
              <div className='rounded-md border p-3 text-xs'>
                <div className='mb-1 font-semibold'>{t('pagesA.drawer.remediation')}</div>
                <p className='text-muted-foreground'>{finding.remediation_hint}</p>
              </div>
            )}
          </section>

          <section className='space-y-3 border-t pt-4'>
            <div className='flex items-center justify-between'>
              <h3 className='text-sm font-semibold'>{t('pagesA.drawer.triage.title')}</h3>
              {!canTriageFix && <Badge variant='outline'>{t('pagesA.drawer.triage.readOnly')}</Badge>}
            </div>
            {!canTriageFix ? (
              <p className='text-muted-foreground text-xs'>{t('pagesA.drawer.triage.readOnlyHint')}</p>
            ) : (<>
            <div className='flex flex-wrap gap-1.5'>
              {STATUS_OPTIONS.filter((opt) => (opt.value === 'false_positive' || opt.value === 'risk_accepted' ? canTriageRisk : true)).map((opt) => (
                <Button key={opt.value} size='sm' variant={status === opt.value ? 'default' : 'outline'} onClick={() => setStatus(opt.value)}>
                  {t(opt.labelKey)}
                </Button>
              ))}
            </div>
            <div className='space-y-1.5'>
              <Label htmlFor='triage-assignee'>{t('flex.findings.assignee')}</Label>
              <select
                id='triage-assignee'
                value={assignedTo}
                onChange={(e) => setAssignedTo(e.target.value)}
                className='bg-background h-9 w-full rounded-md border px-3 text-sm'
              >
                <option value=''>{t('flex.findings.unassigned')}</option>
                {members.map((member) => (
                  <option key={member.user_id} value={member.user_id}>
                    {member.email ?? member.user_id.slice(0, 8)}
                  </option>
                ))}
              </select>
            </div>
            <div className='space-y-1.5'>
              <Label htmlFor='triage-reason'>{t('pagesA.drawer.triage.reasonLabel')} {(status === 'false_positive' || status === 'risk_accepted') ? t('pagesA.drawer.triage.required') : t('pagesA.drawer.triage.optional')}</Label>
              <Textarea id='triage-reason' rows={2} value={reason} onChange={(e) => setReason(e.target.value)} placeholder={t('pagesA.drawer.triage.reasonPlaceholder')} />
            </div>
            {status === 'risk_accepted' && (
              <div className='space-y-1.5'>
                <Label htmlFor='triage-expiry'>{t('pagesA.drawer.triage.expiresLabel', { days: maxAcceptanceDays })}</Label>
                <Input id='triage-expiry' type='date' min={minDate} max={maxDate} value={expiresAt} onChange={(e) => setExpiresAt(e.target.value)} />
              </div>
            )}
            {error && <p className='text-destructive text-xs'>{error}</p>}
            <Button onClick={handleSubmit} disabled={saving} className='w-full'>
              {saving ? t('pagesA.drawer.triage.updating') : t('pagesA.drawer.triage.submit')}
            </Button>
            </>)} 
          </section>

          <section className='space-y-2 border-t pt-4'>
            <h3 className='text-sm font-semibold'>{t('pagesA.drawer.audit.title')}</h3>
            {(finding.audit_trail ?? []).length === 0 ? (
              <p className='text-muted-foreground text-xs'>{t('pagesA.drawer.audit.empty')}</p>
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
