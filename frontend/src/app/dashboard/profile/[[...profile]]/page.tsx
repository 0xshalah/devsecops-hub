'use client';

import { Suspense, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { toast } from 'sonner';
import { signOutAction } from '@/app/actions/auth';
import { useI18n } from '@/components/i18n/locale-provider';
import PageContainer from '@/components/layout/page-container';
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Skeleton } from '@/components/ui/skeleton';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { apiFetch, type AuthMeResponse } from '@/lib/auth-client';
import { saveDisplayPreferences, type TableDensity } from '@/lib/display-preferences';
import { useDisplayPreferences } from '@/hooks/use-display-preferences';
import { usePermissions } from '@/lib/permissions';

interface SessionItem {
  id: string;
  user_agent: string;
  ip_address: string;
  last_seen_at: string;
  is_current: boolean;
}

interface MCPTokenRow {
  id: string;
  name: string;
  token_prefix: string;
  scopes: string[];
  status: 'active' | 'revoked' | 'expired';
  expires_at: string;
  last_used_at: string | null;
}

function ProfileContent() {
  const { t } = useI18n();
  const searchParams = useSearchParams();
  const { can, loading: permLoading } = usePermissions();
  const canManageSession = can('auth:session');
  const canManageMcpTokens = can('connectors:write');
  const tabParam = searchParams.get('tab');
  const [tab, setTab] = useState(tabParam ?? 'account');
  const [me, setMe] = useState<AuthMeResponse | null>(null);
  const [fullName, setFullName] = useState('');
  const [avatarUrl, setAvatarUrl] = useState('');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [mcpTokens, setMcpTokens] = useState<MCPTokenRow[]>([]);
  const [profileLoading, setProfileLoading] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);
  const [revokeAllOpen, setRevokeAllOpen] = useState(false);
  const [revokingAll, setRevokingAll] = useState(false);
  const [deletion, setDeletion] = useState<{ status: string; execute_after: string | null } | null>(null);
  const display = useDisplayPreferences();

  function updateDisplay(patch: Partial<typeof display>) {
    saveDisplayPreferences({ ...display, ...patch });
    toast.success(t('pagesD.profile.display.saved'));
  }

  useEffect(() => {
    let active = true;
    void apiFetch('/api/v1/account/deletion')
      .then(async (res) => {
        if (!active || !res.ok) return;
        const body = await res.json();
        if (active) setDeletion(body);
      })
      .catch(() => null);
    return () => {
      active = false;
    };
  }, []);

  async function requestAccountDeletion() {
    if (!window.confirm(t('flex.account.deleteConfirm'))) return;
    const res = await apiFetch('/api/v1/account/deletion', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reason: 'requested from profile page' })
    }).catch(() => null);
    if (!res?.ok) {
      toast.error(t('flex.account.deleteFailed'));
      return;
    }
    setDeletion(await res.json());
    toast.success(t('flex.account.deleteRequested'));
  }

  async function cancelAccountDeletion() {
    const res = await apiFetch('/api/v1/account/deletion', { method: 'DELETE' }).catch(() => null);
    if (!res?.ok) {
      toast.error(t('flex.account.cancelFailed'));
      return;
    }
    setDeletion({ status: 'none', execute_after: null });
    toast.success(t('flex.account.cancelled'));
  }

  const loadProfile = useCallback(async () => {
    const [meRes, sesRes] = await Promise.all([
      apiFetch('/api/v1/auth/me').catch(() => null),
      apiFetch('/api/v1/profile/sessions').catch(() => null)
    ]);
    if (meRes?.ok) {
      const data: AuthMeResponse = await meRes.json();
      setMe(data);
      setFullName(data.user.full_name);
      setAvatarUrl(data.user.avatar_url ?? '');
    }
    if (sesRes?.ok) {
      const data = await sesRes.json();
      setSessions(data.items ?? []);
    }
  }, []);

  useEffect(() => {
    let active = true;
    void Promise.all([
      apiFetch('/api/v1/auth/me').catch(() => null),
      apiFetch('/api/v1/profile/sessions').catch(() => null)
    ]).then(async ([meRes, sesRes]) => {
      if (!active) return;
      if (meRes?.ok) {
        const data: AuthMeResponse = await meRes.json();
        if (active) {
          setMe(data);
          setFullName(data.user.full_name);
          setAvatarUrl(data.user.avatar_url ?? '');
        }
      }
      if (sesRes?.ok) {
        const data = await sesRes.json();
        if (active) setSessions(data.items ?? []);
      }
      if (active) setProfileLoading(false);
    });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (permLoading || !canManageMcpTokens) return;
    let active = true;
    void apiFetch('/api/v1/mcp-tokens')
      .then(async (res) => {
        if (!active || !res.ok) return;
        const data = await res.json();
        if (active) setMcpTokens(Array.isArray(data.items) ? data.items : []);
      })
      .catch(() => null);
    return () => {
      active = false;
    };
  }, [permLoading, canManageMcpTokens]);

  async function handleSaveAccount(e: React.SyntheticEvent<HTMLFormElement>) {
    e.preventDefault();
    const res = await apiFetch('/api/v1/profile', {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ full_name: fullName.trim(), avatar_url: avatarUrl.trim() })
    }).catch(() => null);
    setNotice(res?.ok ? t('pagesD.profile.notice.accountSaved') : t('pagesD.profile.notice.accountFailed'));
    if (res?.ok) void loadProfile();
  }

  async function handleChangePassword(e: React.SyntheticEvent<HTMLFormElement>) {
    e.preventDefault();
    const res = await apiFetch('/api/v1/profile/change-password', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword })
    }).catch(() => null);
    if (!res?.ok) {
      const err = await res?.json().catch(() => ({ detail: t('pagesD.profile.notice.passwordFailed') }));
      setNotice(err?.detail ?? t('pagesD.profile.notice.passwordFailed'));
      return;
    }
    setCurrentPassword('');
    setNewPassword('');
    setNotice(t('pagesD.profile.notice.passwordUpdated'));
    void loadProfile();
  }

  async function handleRevokeSession(sessionId: string) {
    const res = await apiFetch(`/api/v1/profile/sessions/${sessionId}`, { method: 'DELETE' }).catch(() => null);
    if (res?.ok) {
      setSessions((prev) => prev.filter((s) => s.id !== sessionId));
      setNotice(t('pagesD.profile.notice.sessionRevoked'));
    }
  }

  async function handleRevokeOtherDevices() {
    const others = sessions.filter((s) => !s.is_current);
    await Promise.all(others.map((s) => apiFetch(`/api/v1/profile/sessions/${s.id}`, { method: 'DELETE' }).catch(() => null)));
    setSessions((prev) => prev.filter((s) => s.is_current));
    setNotice(t('pagesD.profile.notice.othersRevoked', { count: others.length }));
  }

  async function handleRevokeAllSessions() {
    if (!canManageSession) return;
    setRevokingAll(true);
    await apiFetch('/api/v1/auth/logout-all', { method: 'POST' }).catch(() => null);
    await signOutAction().catch(() => null);
    setMe(null);
    setSessions([]);
    setRevokeAllOpen(false);
    setRevokingAll(false);
    toast.success(t('pagesD.profile.notice.allSessionsRevoked'));
    window.location.assign('/login');
  }

  const initials = (fullName || me?.user.email || 'U').slice(0, 2).toUpperCase();

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div>
          <h1 className='text-2xl font-semibold tracking-tight'>{t('pagesD.profile.title')}</h1>
          <p className='text-muted-foreground text-sm'>
            {t('pagesD.profile.subtitle')}
          </p>
        </div>
        {notice && <p className='text-muted-foreground rounded-md border px-3 py-2 text-sm'>{notice}</p>}

        <Tabs value={tab} onValueChange={setTab} orientation='vertical' className='flex flex-col gap-6 md:flex-row'>
          <TabsList className='flex h-auto w-full flex-row justify-start overflow-x-auto md:w-56 md:flex-col md:items-stretch'>
            <TabsTrigger value='account' className='justify-start'>{t('pagesD.profile.tab.account')}</TabsTrigger>
            <TabsTrigger value='display' className='justify-start'>{t('pagesD.profile.tab.display')}</TabsTrigger>
            <TabsTrigger value='security' className='justify-start'>{t('pagesD.profile.tab.security')}</TabsTrigger>
            <TabsTrigger value='sessions' className='justify-start'>{t('pagesD.profile.tab.sessions')}</TabsTrigger>
            <TabsTrigger value='cli-tokens' className='justify-start'>{t('pagesD.profile.tab.tokens')}</TabsTrigger>
          </TabsList>

          <div className='flex-1'>
            <TabsContent value='account' className='mt-0'>
              <Card>
                <CardHeader>
                  <CardTitle>{t('pagesD.profile.account.title')}</CardTitle>
                  <CardDescription>{t('pagesD.profile.account.description')}</CardDescription>
                </CardHeader>
                <CardContent className='space-y-6'>
                  <form onSubmit={handleSaveAccount} className='space-y-4'>
                    <div className='flex items-center gap-4'>
                      <Avatar className='h-14 w-14'>
                        {avatarUrl && <AvatarImage src={avatarUrl} alt={fullName} />}
                        <AvatarFallback>{initials}</AvatarFallback>
                      </Avatar>
                      <div className='text-sm'>
                        {profileLoading || !me ? (
                          <div className='space-y-1.5'>
                            <Skeleton className='h-4 w-44' />
                            <Skeleton className='h-5 w-16' />
                          </div>
                        ) : (
                          <>
                            <div className='font-medium'>{me.user.email}</div>
                            <Badge variant='secondary' className='mt-1 capitalize'>{me.role}</Badge>
                          </>
                        )}
                      </div>
                    </div>
                    <div className='grid gap-4 sm:grid-cols-2'>
                      <div className='space-y-1.5'>
                        <Label htmlFor='prof-name'>{t('pagesD.profile.account.fullName')}</Label>
                        <Input id='prof-name' value={fullName} onChange={(e) => setFullName(e.target.value)} />
                      </div>
                      <div className='space-y-1.5'>
                        <Label htmlFor='prof-avatar'>{t('pagesD.profile.account.avatarUrl')}</Label>
                        <Input id='prof-avatar' value={avatarUrl} onChange={(e) => setAvatarUrl(e.target.value)} placeholder='https://...' />
                      </div>
                    </div>
                    <Button type='submit'>{t('pagesD.profile.account.save')}</Button>
                  </form>
                  <div className='space-y-2 border-t pt-4'>
                    <div className='text-sm font-medium'>{t('pagesD.profile.account.workspaces')}</div>
                    {(me?.workspaces ?? []).map((ws) => (
                      <div key={ws.id} className='flex items-center justify-between rounded-md border p-2.5 text-sm'>
                        <span>{ws.name} ({ws.mode})</span>
                        <Badge variant='outline' className='capitalize'>{ws.role}</Badge>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
              <Card className='mt-4 border-destructive/40'>
                <CardHeader>
                  <CardTitle className='text-destructive'>{t('flex.account.deleteTitle')}</CardTitle>
                  <CardDescription>{t('flex.account.deleteDescription')}</CardDescription>
                </CardHeader>
                <CardContent className='space-y-3'>
                  {deletion?.status === 'pending' ? (
                    <>
                      <p className='text-sm'>
                        {t('flex.account.deletePending', {
                          date: deletion.execute_after?.slice(0, 10) ?? '-'
                        })}
                      </p>
                      <Button variant='outline' onClick={() => void cancelAccountDeletion()}>
                        {t('flex.account.cancelDelete')}
                      </Button>
                    </>
                  ) : (
                    <Button variant='destructive' onClick={() => void requestAccountDeletion()}>
                      {t('flex.account.deleteButton')}
                    </Button>
                  )}
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='display' className='mt-0'>
              <Card>
                <CardHeader>
                  <CardTitle>{t('pagesD.profile.display.title')}</CardTitle>
                  <CardDescription>{t('pagesD.profile.display.description')}</CardDescription>
                </CardHeader>
                <CardContent className='max-w-md space-y-4'>
                  <div className='space-y-1.5'>
                    <Label htmlFor='display-density'>{t('pagesD.profile.display.density')}</Label>
                    <select
                      id='display-density'
                      value={display.density}
                      onChange={(e) => updateDisplay({ density: e.target.value as TableDensity })}
                      className='flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm'
                    >
                      <option value='comfortable'>{t('pagesD.profile.display.densityComfortable')}</option>
                      <option value='compact'>{t('pagesD.profile.display.densityCompact')}</option>
                    </select>
                  </div>
                  <div className='space-y-1.5'>
                    <Label htmlFor='display-landing'>{t('pagesD.profile.display.landing')}</Label>
                    <select
                      id='display-landing'
                      value={display.landingPage}
                      onChange={(e) =>
                        updateDisplay({ landingPage: e.target.value as typeof display.landingPage })
                      }
                      className='flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm'
                    >
                      <option value='overview'>{t('pagesD.profile.display.landingOverview')}</option>
                      <option value='findings'>{t('pagesD.profile.display.landingFindings')}</option>
                      <option value='scan-runs'>{t('pagesD.profile.display.landingScanRuns')}</option>
                      <option value='notifications'>{t('pagesD.profile.display.landingNotifications')}</option>
                    </select>
                  </div>
                  <p className='text-muted-foreground text-xs'>{t('pagesD.profile.display.hint')}</p>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='security' className='mt-0 space-y-4'>
              <Card>
                <CardHeader>
                  <CardTitle>{t('pagesD.profile.security.changeTitle')}</CardTitle>
                  <CardDescription>{t('pagesD.profile.security.changeDescription')}</CardDescription>
                </CardHeader>
                <CardContent>
                  <form onSubmit={handleChangePassword} className='max-w-md space-y-4'>
                    <div className='space-y-1.5'>
                      <Label htmlFor='cur-pw'>{t('pagesD.profile.security.current')}</Label>
                      <Input id='cur-pw' type='password' required value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} />
                    </div>
                    <div className='space-y-1.5'>
                      <Label htmlFor='new-pw'>{t('pagesD.profile.security.new')}</Label>
                      <Input id='new-pw' type='password' required minLength={12} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
                    </div>
                    <Button type='submit'>{t('pagesD.profile.security.update')}</Button>
                  </form>
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle className='text-base'>{t('pagesD.profile.security.twofaTitle')}</CardTitle>
                  <CardDescription>{t('pagesD.profile.security.twofaDescription')}</CardDescription>
                </CardHeader>
                <CardContent>
                  <Badge variant='outline'>{t('pagesD.profile.security.twofaReady')}</Badge>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='sessions' className='mt-0'>
              <Card>
                <CardHeader className='flex flex-row flex-wrap items-center justify-between gap-2'>
                  <div>
                    <CardTitle>{t('pagesD.profile.tab.sessions')}</CardTitle>
                    <CardDescription>{t('pagesD.profile.sessions.description')}</CardDescription>
                  </div>
                  <div className='flex flex-wrap items-center gap-2'>
                    <Button variant='outline' size='sm' onClick={() => void handleRevokeOtherDevices()}>
                      {t('pagesD.profile.sessions.logoutOthers')}
                    </Button>
                    {canManageSession && (
                      <Button variant='destructive' size='sm' onClick={() => setRevokeAllOpen(true)}>
                        {t('pagesD.profile.sessions.revokeAll')}
                      </Button>
                    )}
                  </div>
                </CardHeader>
                <CardContent className='space-y-2 text-sm'>
                  {sessions.length === 0 ? (
                    <p className='text-muted-foreground text-xs'>{t('pagesD.profile.sessions.empty')}</p>
                  ) : (
                    sessions.map((s) => (
                      <div key={s.id} className='flex flex-wrap items-center justify-between gap-2 rounded-md border p-3'>
                        <div>
                          <div className='flex items-center gap-2 font-medium'>
                            <span className='max-w-md truncate'>{s.user_agent}</span>
                            {s.is_current && <Badge>{t('pagesD.profile.sessions.current')}</Badge>}
                          </div>
                          <div className='text-muted-foreground text-xs tabular-nums'>
                            {t('pagesD.profile.sessions.meta', {
                              ip: s.ip_address,
                              time: s.last_seen_at.slice(0, 19).replace('T', ' ')
                            })}
                          </div>
                        </div>
                        {!s.is_current && (
                          <Button variant='destructive' size='sm' onClick={() => void handleRevokeSession(s.id)}>{t('pagesD.profile.sessions.revoke')}</Button>
                        )}
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='cli-tokens' className='mt-0'>
              <Card>
                <CardHeader className='flex flex-row flex-wrap items-center justify-between gap-2'>
                  <div>
                    <CardTitle>{t('pagesD.profile.tokens.title')}</CardTitle>
                    <CardDescription>{t('pagesD.profile.tokens.description')}</CardDescription>
                  </div>
                  {canManageMcpTokens && (
                    <Button size='sm' variant='outline' render={<Link href='/dashboard/mcp-tokens' aria-label={t('pagesD.profile.tokens.manage')} />}>
                      {t('pagesD.profile.tokens.manage')}
                    </Button>
                  )}
                </CardHeader>
                <CardContent className='space-y-3 text-sm'>
                  {!canManageMcpTokens ? (
                    <div className='rounded-md border bg-muted/30 p-4 text-xs text-muted-foreground'>
                      {t('pagesD.profile.tokens.forbidden')}
                    </div>
                  ) : mcpTokens.length === 0 ? (
                    <div className='rounded-md border bg-muted/30 p-4 text-xs text-muted-foreground'>
                      {t('pagesD.profile.tokens.empty')}
                    </div>
                  ) : (
                    mcpTokens.map((tok) => (
                      <div key={tok.id} className='flex flex-wrap items-center justify-between gap-3 rounded-md border p-3 text-xs'>
                        <div className='min-w-0 space-y-1'>
                          <div className='flex flex-wrap items-center gap-2'>
                            <span className='font-medium text-foreground'>{tok.name}</span>
                            <span className='font-mono text-muted-foreground'>{tok.token_prefix}****</span>
                            <Badge variant={tok.status === 'active' ? 'default' : 'secondary'} className='capitalize'>
                              {tok.status}
                            </Badge>
                          </div>
                          <div className='font-mono text-[11px] text-muted-foreground tabular-nums'>
                            {t('pagesD.profile.tokens.meta', {
                              date: tok.expires_at.slice(0, 10),
                              time: tok.last_used_at ? tok.last_used_at.slice(0, 16).replace('T', ' ') : t('pagesD.profile.tokens.never')
                            })}
                          </div>
                        </div>
                        <div className='flex flex-wrap gap-1'>
                          {tok.scopes.map((sc) => (
                            <Badge key={sc} variant='outline' className='font-mono text-[10px]'>
                              {sc}
                            </Badge>
                          ))}
                        </div>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            </TabsContent>
          </div>
        </Tabs>

        <Dialog open={revokeAllOpen} onOpenChange={setRevokeAllOpen}>
          <DialogContent className='sm:max-w-md'>
            <DialogHeader>
              <DialogTitle>{t('pagesD.profile.dialog.revokeAllTitle')}</DialogTitle>
              <DialogDescription>
                {t('pagesD.profile.dialog.revokeAllDescription')}
              </DialogDescription>
            </DialogHeader>
            <DialogFooter>
              <Button type='button' variant='outline' onClick={() => setRevokeAllOpen(false)}>{t('common.cancel')}</Button>
              <Button variant='destructive' disabled={revokingAll} onClick={() => void handleRevokeAllSessions()}>
                {revokingAll ? t('pagesD.profile.dialog.revoking') : t('pagesD.profile.dialog.revokeAllConfirm')}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>
    </PageContainer>
  );
}

export default function ProfilePage() {
  const { t } = useI18n();
  return (
    <Suspense fallback={<div className='p-6 text-sm'>{t('pagesD.profile.loading')}</div>}>
      <ProfileContent />
    </Suspense>
  );
}
