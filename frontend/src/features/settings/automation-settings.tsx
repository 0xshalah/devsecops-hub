'use client';

import { useEffect, useState } from 'react';
import { IconRobot, IconCheck, IconTrash, IconX } from '@tabler/icons-react';
import { useOptionalI18n } from '@/components/i18n/locale-provider';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { apiFetch } from '@/lib/auth-client';
import { toast } from 'sonner';

type RuleType = 'auto_triage' | 'auto_archive' | 'auto_retest' | 'digest' | 'approval';

interface AutomationRule {
  id: string;
  name: string;
  rule_type: RuleType;
  enabled: boolean;
  config: Record<string, unknown>;
  last_run_at?: string | null;
}

interface ApprovalItem {
  id: string;
  action: string;
  resource_type: string;
  resource_id?: string | null;
  status: string;
  requested_by_email?: string | null;
  created_at?: string | null;
}

const RULE_TYPES: RuleType[] = ['auto_triage', 'auto_archive', 'auto_retest', 'digest', 'approval'];

export function AutomationSettings() {
  const { t } = useOptionalI18n();
  const [rules, setRules] = useState<AutomationRule[]>([]);
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [name, setName] = useState('');
  const [ruleType, setRuleType] = useState<RuleType>('auto_triage');
  const [minSeverity, setMinSeverity] = useState('P0_CRITICAL');
  const [kevOnly, setKevOnly] = useState(false);
  const [days, setDays] = useState('30');
  const [lookbackDays, setLookbackDays] = useState('7');
  const [cadence, setCadence] = useState('daily');
  const [actions, setActions] = useState('records.bulk_archive');
  const [requestAction, setRequestAction] = useState('records.bulk_archive');
  const [requestResourceType, setRequestResourceType] = useState('finding');
  const [requestResourceId, setRequestResourceId] = useState('');
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    void Promise.all([
      apiFetch('/api/v1/automation/rules').catch(() => null),
      apiFetch('/api/v1/approvals').catch(() => null)
    ]).then(async ([ruleRes, approvalRes]) => {
      if (!active) return;
      if (ruleRes?.ok) {
        const body = await ruleRes.json();
        if (active) setRules(Array.isArray(body.items) ? body.items : []);
      }
      if (approvalRes?.ok) {
        const body = await approvalRes.json();
        if (active) setApprovals(Array.isArray(body.items) ? body.items : []);
      }
      setLoading(false);
    });
    return () => {
      active = false;
    };
  }, [reloadKey]);

  function ruleConfig(): Record<string, unknown> {
    if (ruleType === 'auto_triage') return { min_severity: minSeverity, kev_only: kevOnly };
    if (ruleType === 'auto_archive') return { days: Number(days) || 30 };
    if (ruleType === 'auto_retest') return { lookback_days: Number(lookbackDays) || 7 };
    if (ruleType === 'digest') return { cadence, interval_hours: cadence === 'weekly' ? 168 : 24 };
    return { actions: actions.split(',').map((item) => item.trim()).filter(Boolean) };
  }

  async function createRule() {
    if (!name.trim()) return;
    setBusy(true);
    const res = await apiFetch('/api/v1/automation/rules', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: name.trim(), rule_type: ruleType, enabled: true, config: ruleConfig() })
    }).catch(() => null);
    setBusy(false);
    if (!res?.ok) {
      const body = res ? await res.json().catch(() => ({})) : {};
      toast.error(String(body.detail ?? t('flex.automation.createFailed')));
      return;
    }
    const created = await res.json();
    setRules((prev) => [created, ...prev]);
    setName('');
    toast.success(t('flex.automation.created'));
  }

  async function toggleRule(rule: AutomationRule) {
    const res = await apiFetch(`/api/v1/automation/rules/${rule.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled: !rule.enabled })
    }).catch(() => null);
    if (!res?.ok) {
      toast.error(t('flex.automation.updateFailed'));
      return;
    }
    const updated = await res.json();
    setRules((prev) => prev.map((item) => (item.id === rule.id ? updated : item)));
  }

  async function deleteRule(id: string) {
    const res = await apiFetch(`/api/v1/automation/rules/${id}`, { method: 'DELETE' }).catch(() => null);
    if (!res?.ok) {
      toast.error(t('flex.automation.deleteFailed'));
      return;
    }
    setRules((prev) => prev.filter((item) => item.id !== id));
  }

  async function runNow() {
    setBusy(true);
    const res = await apiFetch('/api/v1/automation/run', { method: 'POST' }).catch(() => null);
    setBusy(false);
    if (!res?.ok) {
      toast.error(t('flex.automation.runFailed'));
      return;
    }
    toast.success(t('flex.automation.ran'));
    setReloadKey((key) => key + 1);
  }

  async function requestApproval() {
    setBusy(true);
    const res = await apiFetch('/api/v1/approvals', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        action: requestAction,
        resource_type: requestResourceType,
        resource_id: requestResourceId.trim() || null,
        reason: 'requested from automation settings'
      })
    }).catch(() => null);
    setBusy(false);
    if (!res?.ok) {
      toast.error(t('flex.approvals.requestFailed'));
      return;
    }
    setRequestResourceId('');
    toast.success(t('flex.approvals.requested'));
    setReloadKey((key) => key + 1);
  }

  async function decide(id: string, decision: 'approved' | 'rejected') {
    setBusy(true);
    const res = await apiFetch(`/api/v1/approvals/${id}/decision`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ decision })
    }).catch(() => null);
    setBusy(false);
    if (!res?.ok) {
      const body = res ? await res.json().catch(() => ({})) : {};
      toast.error(String(body.detail ?? t('flex.approvals.decideFailed')));
      return;
    }
    toast.success(t('flex.approvals.decided'));
    setReloadKey((key) => key + 1);
  }

  return (
    <div className='space-y-4'>
      <Card>
        <CardHeader>
          <CardTitle className='flex items-center gap-2 text-base'>
            <IconRobot className='h-4 w-4' />
            {t('flex.automation.title')}
          </CardTitle>
          <CardDescription>{t('flex.automation.description')}</CardDescription>
        </CardHeader>
        <CardContent className='space-y-4'>
          <div className='grid gap-2 sm:grid-cols-2 lg:grid-cols-4'>
            <Input value={name} onChange={(e) => setName(e.target.value)} placeholder={t('flex.automation.name')} />
            <select
              aria-label={t('flex.automation.type')}
              value={ruleType}
              onChange={(e) => setRuleType(e.target.value as RuleType)}
              className='border-input bg-background h-9 rounded-md border px-2 text-sm'
            >
              {RULE_TYPES.map((type) => (
                <option key={type} value={type}>{t(`flex.automation.type.${type}`)}</option>
              ))}
            </select>
            {ruleType === 'auto_triage' && (
              <>
                <select
                  aria-label={t('flex.automation.minSeverity')}
                  value={minSeverity}
                  onChange={(e) => setMinSeverity(e.target.value)}
                  className='border-input bg-background h-9 rounded-md border px-2 text-sm'
                >
                  {['P0_CRITICAL', 'P1_HIGH', 'P2_MEDIUM', 'P3_LOW'].map((level) => (
                    <option key={level} value={level}>{level}</option>
                  ))}
                </select>
                <label className='flex items-center gap-2 text-sm'>
                  <input type='checkbox' checked={kevOnly} onChange={(e) => setKevOnly(e.target.checked)} />
                  {t('flex.automation.kevOnly')}
                </label>
              </>
            )}
            {ruleType === 'auto_archive' && (
              <Input value={days} onChange={(e) => setDays(e.target.value)} inputMode='numeric' placeholder={t('flex.automation.days')} />
            )}
            {ruleType === 'auto_retest' && (
              <Input value={lookbackDays} onChange={(e) => setLookbackDays(e.target.value)} inputMode='numeric' placeholder={t('flex.automation.lookback')} />
            )}
            {ruleType === 'digest' && (
              <select
                aria-label={t('flex.automation.cadence')}
                value={cadence}
                onChange={(e) => setCadence(e.target.value)}
                className='border-input bg-background h-9 rounded-md border px-2 text-sm'
              >
                <option value='daily'>{t('flex.automation.daily')}</option>
                <option value='weekly'>{t('flex.automation.weekly')}</option>
              </select>
            )}
            {ruleType === 'approval' && (
              <Input value={actions} onChange={(e) => setActions(e.target.value)} placeholder='records.bulk_archive' />
            )}
            <Button disabled={busy || !name.trim()} onClick={() => void createRule()}>
              {t('flex.automation.add')}
            </Button>
            <Button variant='outline' disabled={busy} onClick={() => void runNow()}>
              {t('flex.automation.run')}
            </Button>
          </div>

          {loading ? (
            <p className='text-xs text-muted-foreground'>{t('flex.automation.loading')}</p>
          ) : rules.length === 0 ? (
            <p className='text-xs text-muted-foreground'>{t('flex.automation.empty')}</p>
          ) : (
            <div className='divide-y text-xs'>
              {rules.map((rule) => (
                <div key={rule.id} className='flex flex-wrap items-center justify-between gap-2 py-2'>
                  <div>
                    <div className='flex items-center gap-2 font-medium'>
                      {rule.name}
                      <Badge variant='outline'>{t(`flex.automation.type.${rule.rule_type}`)}</Badge>
                    </div>
                    <div className='text-muted-foreground'>
                      {rule.last_run_at ? `${t('flex.automation.lastRun')}: ${new Date(rule.last_run_at).toLocaleString()}` : t('flex.automation.never')}
                    </div>
                  </div>
                  <div className='flex items-center gap-1.5'>
                    <Button size='sm' variant='outline' onClick={() => void toggleRule(rule)}>
                      {rule.enabled ? t('flex.automation.disable') : t('flex.automation.enable')}
                    </Button>
                    <Button size='sm' variant='ghost' aria-label={t('flex.automation.delete')} onClick={() => void deleteRule(rule.id)}>
                      <IconTrash className='h-3.5 w-3.5' />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className='text-base'>{t('flex.approvals.title')}</CardTitle>
          <CardDescription>{t('flex.approvals.description')}</CardDescription>
        </CardHeader>
        <CardContent className='space-y-3'>
          <div className='grid gap-2 sm:grid-cols-4'>
            <Input value={requestAction} onChange={(e) => setRequestAction(e.target.value)} placeholder={t('flex.approvals.action')} />
            <Input value={requestResourceType} onChange={(e) => setRequestResourceType(e.target.value)} placeholder={t('flex.approvals.resourceType')} />
            <Input value={requestResourceId} onChange={(e) => setRequestResourceId(e.target.value)} placeholder={t('flex.approvals.resourceId')} />
            <Button variant='outline' disabled={busy || !requestAction.trim() || !requestResourceType.trim()} onClick={() => void requestApproval()}>
              {t('flex.approvals.request')}
            </Button>
          </div>
          {approvals.length === 0 ? (
            <p className='text-xs text-muted-foreground'>{t('flex.approvals.empty')}</p>
          ) : (
            <div className='divide-y text-xs'>
              {approvals.map((item) => (
                <div key={item.id} className='flex flex-wrap items-center justify-between gap-2 py-2'>
                  <div>
                    <div className='font-medium'>{item.action} · {item.resource_type}{item.resource_id ? ` · ${item.resource_id}` : ''}</div>
                    <div className='text-muted-foreground'>
                      {item.requested_by_email} · {item.status}
                      {item.created_at ? ` · ${new Date(item.created_at).toLocaleString()}` : ''}
                    </div>
                  </div>
                  {item.status === 'pending' && (
                    <div className='flex gap-1.5'>
                      <Button size='sm' variant='outline' disabled={busy} onClick={() => void decide(item.id, 'approved')}>
                        <IconCheck className='mr-1 h-3.5 w-3.5' />
                        {t('flex.approvals.approve')}
                      </Button>
                      <Button size='sm' variant='ghost' disabled={busy} onClick={() => void decide(item.id, 'rejected')}>
                        <IconX className='mr-1 h-3.5 w-3.5' />
                        {t('flex.approvals.reject')}
                      </Button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
