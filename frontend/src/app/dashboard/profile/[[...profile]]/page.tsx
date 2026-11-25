'use client';

import { Suspense, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { toast } from 'sonner';
import { signOutAction } from '@/app/actions/auth';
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

  async function handleSaveAccount(e: React.FormEvent) {
    e.preventDefault();
    const res = await apiFetch('/api/v1/profile', {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ full_name: fullName.trim(), avatar_url: avatarUrl.trim() })
    }).catch(() => null);
    setNotice(res?.ok ? 'Account profile updated.' : 'Failed to update profile.');
    if (res?.ok) void loadProfile();
  }

  async function handleChangePassword(e: React.FormEvent) {
    e.preventDefault();
    const res = await apiFetch('/api/v1/profile/change-password', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword })
    }).catch(() => null);
    if (!res?.ok) {
      const err = await res?.json().catch(() => ({ detail: 'Password update failed' }));
      setNotice(err?.detail ?? 'Password update failed.');
      return;
    }
    setCurrentPassword('');
    setNewPassword('');
    setNotice('Password updated and other device sessions revoked.');
    void loadProfile();
  }

  async function handleRevokeSession(sessionId: string) {
    const res = await apiFetch(`/api/v1/profile/sessions/${sessionId}`, { method: 'DELETE' }).catch(() => null);
    if (res?.ok) {
      setSessions((prev) => prev.filter((s) => s.id !== sessionId));
      setNotice('Session revoked.');
    }
  }

  async function handleRevokeOtherDevices() {
    const others = sessions.filter((s) => !s.is_current);
    await Promise.all(others.map((s) => apiFetch(`/api/v1/profile/sessions/${s.id}`, { method: 'DELETE' }).catch(() => null)));
    setSessions((prev) => prev.filter((s) => s.is_current));
    setNotice(`Revoked ${others.length} other device session(s).`);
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
    toast.success('All device sessions revoked.');
    window.location.assign('/login');
  }

  const initials = (fullName || me?.user.email || 'U').slice(0, 2).toUpperCase();

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div>
          <h1 className='text-2xl font-semibold tracking-tight'>Profile &amp; Security</h1>
          <p className='text-muted-foreground text-sm'>
            Manage your personal account, password, active device sessions, and personal CLI tokens.
          </p>
        </div>
        {notice && <p className='text-muted-foreground rounded-md border px-3 py-2 text-sm'>{notice}</p>}

        <Tabs value={tab} onValueChange={setTab} orientation='vertical' className='flex flex-col gap-6 md:flex-row'>
          <TabsList className='flex h-auto w-full flex-row justify-start overflow-x-auto md:w-56 md:flex-col md:items-stretch'>
            <TabsTrigger value='account' className='justify-start'>Account</TabsTrigger>
            <TabsTrigger value='security' className='justify-start'>Security</TabsTrigger>
            <TabsTrigger value='sessions' className='justify-start'>Active Sessions</TabsTrigger>
            <TabsTrigger value='cli-tokens' className='justify-start'>Personal CLI Tokens</TabsTrigger>
          </TabsList>

          <div className='flex-1'>
            <TabsContent value='account' className='mt-0'>
              <Card>
                <CardHeader>
                  <CardTitle>Account Identity</CardTitle>
                  <CardDescription>Personal profile details and workspace memberships.</CardDescription>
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
                        <Label htmlFor='prof-name'>Full Name</Label>
                        <Input id='prof-name' value={fullName} onChange={(e) => setFullName(e.target.value)} />
                      </div>
                      <div className='space-y-1.5'>
                        <Label htmlFor='prof-avatar'>Avatar URL</Label>
                        <Input id='prof-avatar' value={avatarUrl} onChange={(e) => setAvatarUrl(e.target.value)} placeholder='https://...' />
                      </div>
                    </div>
                    <Button type='submit'>Save Account</Button>
                  </form>
                  <div className='space-y-2 border-t pt-4'>
                    <div className='text-sm font-medium'>Workspaces &amp; Roles</div>
                    {(me?.workspaces ?? []).map((ws) => (
                      <div key={ws.id} className='flex items-center justify-between rounded-md border p-2.5 text-sm'>
                        <span>{ws.name} ({ws.mode})</span>
                        <Badge variant='outline' className='capitalize'>{ws.role}</Badge>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='security' className='mt-0 space-y-4'>
              <Card>
                <CardHeader>
                  <CardTitle>Change Password</CardTitle>
                  <CardDescription>Requires current password (Argon2id, min. 12 chars). Revokes other devices.</CardDescription>
                </CardHeader>
                <CardContent>
                  <form onSubmit={handleChangePassword} className='max-w-md space-y-4'>
                    <div className='space-y-1.5'>
                      <Label htmlFor='cur-pw'>Current Password</Label>
                      <Input id='cur-pw' type='password' required value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} />
                    </div>
                    <div className='space-y-1.5'>
                      <Label htmlFor='new-pw'>New Password (min. 12 characters)</Label>
                      <Input id='new-pw' type='password' required minLength={12} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
                    </div>
                    <Button type='submit'>Update Password</Button>
                  </form>
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle className='text-base'>Two-Factor Authentication (2FA / TOTP)</CardTitle>
                  <CardDescription>Authenticator app enrollment slot prepared for Phase 4 SaaS hardening.</CardDescription>
                </CardHeader>
                <CardContent>
                  <Badge variant='outline'>TOTP Ready</Badge>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='sessions' className='mt-0'>
              <Card>
                <CardHeader className='flex flex-row flex-wrap items-center justify-between gap-2'>
                  <div>
                    <CardTitle>Active Sessions</CardTitle>
                    <CardDescription>HttpOnly cookie sessions across your signed-in devices.</CardDescription>
                  </div>
                  <div className='flex flex-wrap items-center gap-2'>
                    <Button variant='outline' size='sm' onClick={() => void handleRevokeOtherDevices()}>
                      Log out other devices
                    </Button>
                    {canManageSession && (
                      <Button variant='destructive' size='sm' onClick={() => setRevokeAllOpen(true)}>
                        Revoke All Sessions
                      </Button>
                    )}
                  </div>
                </CardHeader>
                <CardContent className='space-y-2 text-sm'>
                  {sessions.length === 0 ? (
                    <p className='text-muted-foreground text-xs'>No active sessions loaded.</p>
                  ) : (
                    sessions.map((s) => (
                      <div key={s.id} className='flex flex-wrap items-center justify-between gap-2 rounded-md border p-3'>
                        <div>
                          <div className='flex items-center gap-2 font-medium'>
                            <span className='max-w-md truncate'>{s.user_agent}</span>
                            {s.is_current && <Badge>Current Session</Badge>}
                          </div>
                          <div className='text-muted-foreground text-xs tabular-nums'>
                            IP {s.ip_address} {'\u00B7'} Last seen {s.last_seen_at.slice(0, 19).replace('T', ' ')}
                          </div>
                        </div>
                        {!s.is_current && (
                          <Button variant='destructive' size='sm' onClick={() => void handleRevokeSession(s.id)}>Revoke</Button>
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
                    <CardTitle>Workspace CLI &amp; MCP Tokens</CardTitle>
                    <CardDescription>Least-privilege tokens for AI coding agents and CLI automation.</CardDescription>
                  </div>
                  {canManageMcpTokens && (
                    <Button size='sm' variant='outline' render={<Link href='/dashboard/mcp-tokens' aria-label='Manage MCP Tokens' />}>
                      Manage MCP Tokens
                    </Button>
                  )}
                </CardHeader>
                <CardContent className='space-y-3 text-sm'>
                  {!canManageMcpTokens ? (
                    <div className='rounded-md border bg-muted/30 p-4 text-xs text-muted-foreground'>
                      Issuing and viewing scoped MCP tokens requires Owner or AppSec permissions in this workspace.
                    </div>
                  ) : mcpTokens.length === 0 ? (
                    <div className='rounded-md border bg-muted/30 p-4 text-xs text-muted-foreground'>
                      No MCP tokens have been created for this workspace yet. Use Manage MCP Tokens to issue a scoped token.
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
                            Expires {tok.expires_at.slice(0, 10)} {'\u00B7'} Last used {tok.last_used_at ? tok.last_used_at.slice(0, 16).replace('T', ' ') : 'Never'}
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
              <DialogTitle>Revoke All Active Sessions?</DialogTitle>
              <DialogDescription>
                This will immediately sign you out of every active device, including this browser, clear your HttpOnly session cookies, and return you to the sign-in screen.
              </DialogDescription>
            </DialogHeader>
            <DialogFooter>
              <Button type='button' variant='outline' onClick={() => setRevokeAllOpen(false)}>Cancel</Button>
              <Button variant='destructive' disabled={revokingAll} onClick={() => void handleRevokeAllSessions()}>
                {revokingAll ? 'Revoking...' : 'Revoke All & Sign Out'}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>
    </PageContainer>
  );
}

export default function ProfilePage() {
  return (
    <Suspense fallback={<div className='p-6 text-sm'>Loading profile...</div>}>
      <ProfileContent />
    </Suspense>
  );
}
