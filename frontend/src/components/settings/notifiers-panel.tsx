'use client';

import { useCallback, useEffect, useState } from 'react';
import { IconBellRinging, IconPlus, IconTrash } from '@tabler/icons-react';
import { toast } from 'sonner';
import { useI18n } from '@/components/i18n/locale-provider';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { apiFetch } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

type Provider = 'slack' | 'discord' | 'whatsapp';

interface NotifierChannel {
  id: string;
  provider: Provider;
  name: string;
  is_enabled: boolean;
  config_masked: Record<string, string>;
  routing_rules: {
    on_policy_fail?: boolean;
    on_kev_detected?: boolean;
    on_sla_breach?: boolean;
    min_severity?: string;
    cooldown_minutes?: number;
  };
  last_sent_at: string | null;
  last_error_sanitized: string | null;
}

export function NotifiersPanel() {
  const { t } = useI18n();
  const { can } = usePermissions();
  const canManage = can('connectors:write');
  const canTest = can('intel:sync');
  // `null` means "not loaded yet": loading is derived instead of being a second piece of state,
  // so the mount effect never has to call setState synchronously.
  const [channels, setChannels] = useState<NotifierChannel[] | null>(null);
  const loading = channels === null;
  const channelList = channels ?? [];
  const [testingId, setTestingId] = useState<string | null>(null);

  // New channel form
  const [provider, setProvider] = useState<Provider>('slack');
  const [name, setName] = useState('');
  const [webhookUrl, setWebhookUrl] = useState('');
  const [waMode, setWaMode] = useState<'fonnte' | 'meta_cloud'>('fonnte');
  const [waToken, setWaToken] = useState('');
  const [waPhoneId, setWaPhoneId] = useState('');
  const [waTarget, setWaTarget] = useState('');
  const [onPolicyFail, setOnPolicyFail] = useState(true);
  const [onKev, setOnKev] = useState(true);
  const [onSlaBreach, setOnSlaBreach] = useState(false);
  const [saving, setSaving] = useState(false);

  const loadChannels = useCallback(async () => {
    if (!canManage) return;
    const res = await apiFetch('/api/v1/notifiers').catch(() => null);
    if (res?.ok) {
      const body = await res.json();
      setChannels(body.items ?? []);
    }
  }, [canManage]);

  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- mount-time fetch of the channel list
    void loadChannels();
  }, [loadChannels]);

  async function handleAddChannel() {
    if (!name.trim()) {
      toast.error(t('misc.notifiers.error.nameRequired'));
      return;
    }
    const config: Record<string, string> =
      provider === 'whatsapp'
        ? {
            mode: waMode,
            webhook_url: webhookUrl.trim(),
            access_token: waToken.trim(),
            phone_number_id: waPhoneId.trim(),
            target_phone: waTarget.trim()
          }
        : { webhook_url: webhookUrl.trim() };

    setSaving(true);
    const res = await apiFetch('/api/v1/notifiers', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        provider,
        name: name.trim(),
        is_enabled: true,
        config,
        routing_rules: {
          on_policy_fail: onPolicyFail,
          on_kev_detected: onKev,
          on_sla_breach: onSlaBreach,
          min_severity: 'high',
          cooldown_minutes: 15
        }
      })
    }).catch(() => null);
    setSaving(false);
    if (!res?.ok) {
      const txt = await res?.text().catch(() => '');
      toast.error(txt || t('misc.notifiers.error.add'));
      return;
    }
    toast.success(t('misc.notifiers.toast.added', { provider: provider.toUpperCase() }));
    setName('');
    setWebhookUrl('');
    setWaToken('');
    void loadChannels();
  }

  async function handleToggle(ch: NotifierChannel, enabled: boolean) {
    const res = await apiFetch(`/api/v1/notifiers/${ch.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ is_enabled: enabled })
    }).catch(() => null);
    if (res?.ok) void loadChannels();
  }

  async function handleDelete(id: string) {
    const res = await apiFetch(`/api/v1/notifiers/${id}`, { method: 'DELETE' }).catch(() => null);
    if (res?.ok) {
      toast.success(t('misc.notifiers.toast.deleted'));
      void loadChannels();
    }
  }

  async function handleTest(id: string) {
    setTestingId(id);
    const res = await apiFetch(`/api/v1/notifiers/${id}/test-alert`, { method: 'POST' }).catch(() => null);
    setTestingId(null);
    if (res?.ok) {
      const body = await res.json();
      if (body.ok) toast.success(t('misc.notifiers.toast.testDelivered'));
      else toast.error(body.error || t('misc.notifiers.error.test'));
      void loadChannels();
    } else {
      toast.error(t('misc.notifiers.error.testRequest'));
    }
  }

  return (
    <div className='space-y-4'>
      <Card>
        <CardHeader>
          <CardTitle>{t('misc.notifiers.title')}</CardTitle>
          <CardDescription>
            {t('misc.notifiers.description')}
          </CardDescription>
        </CardHeader>
        <CardContent className='space-y-3'>
          {loading ? (
            <p className='text-muted-foreground text-sm'>{t('misc.notifiers.loading')}</p>
          ) : channelList.length === 0 ? (
            <p className='text-muted-foreground text-sm'>{t('misc.notifiers.empty')}</p>
          ) : (
            channelList.map((ch) => (
              <div key={ch.id} className='flex flex-col gap-2 rounded-md border p-3 text-sm'>
                <div className='flex flex-wrap items-center justify-between gap-2'>
                  <div className='flex items-center gap-2'>
                    <span className='font-medium'>{ch.name}</span>
                    <Badge variant='outline' className='uppercase'>{ch.provider}</Badge>
                    {ch.config_masked.webhook_url_masked && (
                      <span className='text-muted-foreground font-mono text-xs'>{ch.config_masked.webhook_url_masked}</span>
                    )}
                  </div>
                  <div className='flex items-center gap-2'>
                    <Switch checked={ch.is_enabled} onCheckedChange={(val) => void handleToggle(ch, val)} disabled={!canManage} />
                    <Button size='sm' variant='outline' disabled={testingId === ch.id || !canTest} onClick={() => void handleTest(ch.id)}>
                      <IconBellRinging className='mr-1 h-3.5 w-3.5' />
                      {testingId === ch.id ? t('misc.notifiers.sending') : t('misc.notifiers.sendTest')}
                    </Button>
                    {canManage && (
                      <Button size='sm' variant='ghost' aria-label={t('misc.notifiers.deleteAria')} onClick={() => void handleDelete(ch.id)}>
                        <IconTrash className='h-3.5 w-3.5' />
                      </Button>
                    )}
                  </div>
                </div>
                <div className='flex flex-wrap gap-1.5 text-xs'>
                  {ch.routing_rules.on_policy_fail && <Badge variant='secondary'>{t('misc.notifiers.badge.policyFail')}</Badge>}
                  {ch.routing_rules.on_kev_detected && <Badge variant='secondary'>{t('misc.notifiers.badge.kev')}</Badge>}
                  {ch.routing_rules.on_sla_breach && <Badge variant='secondary'>{t('misc.notifiers.badge.sla')}</Badge>}
                  {ch.last_sent_at && <span className='text-muted-foreground'>{t('misc.notifiers.lastSent', { time: ch.last_sent_at.slice(0, 16).replace('T', ' ') })}</span>}
                </div>
                {ch.last_error_sanitized && (
                  <div className='border-destructive/40 bg-destructive/10 text-destructive rounded border px-2.5 py-1.5 text-xs'>
                    {ch.last_error_sanitized}
                  </div>
                )}
              </div>
            ))
          )}
        </CardContent>
      </Card>

      {canManage && (
        <Card>
          <CardHeader>
            <CardTitle className='text-base'>{t('misc.notifiers.addTitle')}</CardTitle>
            <CardDescription>{t('misc.notifiers.addDescription')}</CardDescription>
          </CardHeader>
          <CardContent className='space-y-3'>
            <div className='grid gap-3 sm:grid-cols-2'>
              <div className='space-y-1.5'>
                <Label>{t('misc.notifiers.field.provider')}</Label>
                <select value={provider} onChange={(e) => setProvider(e.target.value as Provider)} className='bg-background h-9 w-full rounded-md border px-3 text-sm'>
                  <option value='slack'>Slack (Block Kit)</option>
                  <option value='discord'>Discord (Embed)</option>
                  <option value='whatsapp'>WhatsApp (Meta Cloud / Fonnte)</option>
                </select>
              </div>
              <div className='space-y-1.5'>
                <Label>{t('misc.notifiers.field.name')}</Label>
                <Input placeholder={t('misc.notifiers.field.namePlaceholder')} value={name} onChange={(e) => setName(e.target.value)} />
              </div>
            </div>

            {provider === 'whatsapp' ? (
              <div className='grid gap-3 sm:grid-cols-2'>
                <div className='space-y-1.5'>
                  <Label>{t('misc.notifiers.field.waMode')}</Label>
                  <select value={waMode} onChange={(e) => setWaMode(e.target.value as 'fonnte' | 'meta_cloud')} className='bg-background h-9 w-full rounded-md border px-3 text-sm'>
                    <option value='fonnte'>Generic / Fonnte Webhook</option>
                    <option value='meta_cloud'>Meta WhatsApp Cloud API</option>
                  </select>
                </div>
                <div className='space-y-1.5'><Label>{t('misc.notifiers.field.targetPhone')}</Label><Input placeholder='628123456789' value={waTarget} onChange={(e) => setWaTarget(e.target.value)} /></div>
                <div className='space-y-1.5'><Label>{t('misc.notifiers.field.gatewayUrl')}</Label><Input placeholder='https://api.fonnte.com/send' value={webhookUrl} onChange={(e) => setWebhookUrl(e.target.value)} /></div>
                <div className='space-y-1.5'><Label>{t('misc.notifiers.field.accessToken')}</Label><Input type='password' value={waToken} onChange={(e) => setWaToken(e.target.value)} /></div>
                {waMode === 'meta_cloud' && (
                  <div className='space-y-1.5 sm:col-span-2'><Label>{t('misc.notifiers.field.phoneNumberId')}</Label><Input value={waPhoneId} onChange={(e) => setWaPhoneId(e.target.value)} /></div>
                )}
              </div>
            ) : (
              <div className='space-y-1.5'>
                <Label>{t('misc.notifiers.field.webhookUrl')}</Label>
                <Input type='password' placeholder='https://hooks.slack.com/services/...' value={webhookUrl} onChange={(e) => setWebhookUrl(e.target.value)} />
              </div>
            )}

            <div className='grid gap-2 pt-1 sm:grid-cols-3'>
              <div className='flex items-center justify-between rounded border px-3 py-2 text-xs'><Label>{t('misc.notifiers.routing.policyFail')}</Label><Switch checked={onPolicyFail} onCheckedChange={setOnPolicyFail} /></div>
              <div className='flex items-center justify-between rounded border px-3 py-2 text-xs'><Label>{t('misc.notifiers.routing.kev')}</Label><Switch checked={onKev} onCheckedChange={setOnKev} /></div>
              <div className='flex items-center justify-between rounded border px-3 py-2 text-xs'><Label>{t('misc.notifiers.routing.sla')}</Label><Switch checked={onSlaBreach} onCheckedChange={setOnSlaBreach} /></div>
            </div>

            <Button size='sm' onClick={() => void handleAddChannel()} disabled={saving}>
              <IconPlus className='mr-1.5 h-4 w-4' />
              {saving ? t('misc.notifiers.adding') : t('misc.notifiers.add')}
            </Button>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
