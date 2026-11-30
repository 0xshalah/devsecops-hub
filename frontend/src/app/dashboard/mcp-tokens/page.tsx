'use client';

import { useCallback, useEffect, useState } from 'react';
import { IconCopy, IconKey, IconPlus, IconShieldLock, IconTerminal2, IconTrash } from '@tabler/icons-react';
import { toast } from 'sonner';
import { useI18n } from '@/components/i18n/locale-provider';
import PageContainer from '@/components/layout/page-container';
import { ConnectCodingAgentCard } from '@/components/mcp/connect-coding-agent-card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Checkbox } from '@/components/ui/checkbox';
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
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { apiFetch } from '@/lib/auth-client';
import type { DictKey } from '@/lib/i18n/config';
import { buildMasterPrompt } from '@/lib/docs-content';
import { usePermissions } from '@/lib/permissions';

type MCPScope = 'mcp:read' | 'mcp:trigger' | 'mcp:triage_propose';

interface MCPTokenRow {
  id: string;
  name: string;
  token_prefix: string;
  scopes: MCPScope[];
  status: 'active' | 'revoked' | 'expired';
  expires_at: string;
  last_used_at: string | null;
  created_at: string | null;
}

const SCOPE_OPTIONS: { id: MCPScope; label: string; descKey: DictKey }[] = [
  { id: 'mcp:read', label: 'mcp:read', descKey: 'pagesD.mcp.scope.read' },
  { id: 'mcp:trigger', label: 'mcp:trigger', descKey: 'pagesD.mcp.scope.trigger' },
  { id: 'mcp:triage_propose', label: 'mcp:triage_propose', descKey: 'pagesD.mcp.scope.triage' }
];

function copyText(val: string, successMessage: string) {
  void navigator.clipboard.writeText(val);
  toast.success(successMessage);
}

export default function MCPTokensPage() {
  const { t } = useI18n();
  const { can, me } = usePermissions();
  const canManage = can('connectors:write');
  const [tokens, setTokens] = useState<MCPTokenRow[]>([]);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [createOpen, setCreateOpen] = useState(false);
  const [name, setName] = useState('');
  const [expiresDays, setExpiresDays] = useState(30);
  const [scopes, setScopes] = useState<MCPScope[]>(['mcp:read']);
  const [creating, setCreating] = useState(false);
  const [createdToken, setCreatedToken] = useState<string | null>(null);
  const [includeTokenInPrompt, setIncludeTokenInPrompt] = useState(false);

  const loadTokens = useCallback(async () => {
    if (!canManage) {
      setLoading(false);
      return;
    }
    const res = await apiFetch('/api/v1/mcp-tokens').catch(() => null);
    if (res?.ok) {
      const body = await res.json();
      setTokens(body.items ?? []);
    }
    setLoading(false);
  }, [canManage]);

  useEffect(() => {
    let cancelled = false;
    async function run() {
      if (!canManage) {
        if (!cancelled) setLoading(false);
        return;
      }
      const res = await apiFetch('/api/v1/mcp-tokens').catch(() => null);
      if (cancelled) return;
      if (res?.ok) {
        const body = await res.json();
        if (!cancelled) setTokens(body.items ?? []);
      }
      if (!cancelled) setLoading(false);
    }
    void run();
    return () => {
      cancelled = true;
    };
  }, [canManage]);

  function toggleScope(scope: MCPScope) {
    setScopes((prev) =>
      prev.includes(scope) ? prev.filter((s) => s !== scope) : [...prev, scope]
    );
  }

  async function handleCreate() {
    if (!name.trim() || scopes.length === 0) {
      toast.error(t('pagesD.mcp.error.nameRequired'));
      return;
    }
    setCreating(true);
    const res = await apiFetch('/api/v1/mcp-tokens', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: name.trim(), scopes, expires_in_days: expiresDays })
    }).catch(() => null);
    setCreating(false);
    if (!res?.ok) {
      toast.error(t('pagesD.mcp.error.createFailed'));
      return;
    }
    const body = await res.json();
    setCreatedToken(body.token ?? null);
    setIncludeTokenInPrompt(false);
    toast.success(t('pagesD.mcp.toast.created'));
    void loadTokens();
  }

  async function handleRevoke(id: string) {
    const res = await apiFetch(`/api/v1/mcp-tokens/${id}`, { method: 'DELETE' }).catch(() => null);
    if (res?.ok) {
      toast.success(t('pagesD.mcp.toast.revoked'));
      void loadTokens();
    } else {
      toast.error(t('pagesD.mcp.error.revokeFailed'));
    }
  }

  function handleCopyOneTimeAgentPrompt() {
    const origin =
      typeof window !== 'undefined'
        ? window.location.origin
        : 'https://devsecops-hub-beta.vercel.app';
    const prompt = buildMasterPrompt({
      origin,
      workspaceSlug: me?.active_workspace?.slug ?? null,
      token: includeTokenInPrompt ? createdToken : null
    });
    copyText(prompt, t('pagesD.mcp.toast.copied', { label: t('pagesD.mcp.copyLabel.agentPrompt') }));
  }

  const displayToken = createdToken || 'dsh_mcp_REPLACE_WITH_YOUR_TOKEN';
  const activeTokenPrefix =
    tokens.find((t) => t.status === 'active')?.token_prefix ?? 'dsh_mcp_';
  const httpSnippet = JSON.stringify(
    {
      mcpServers: {
        'devsecops-hub': {
          url: 'http://127.0.0.1:8001/mcp',
          headers: { Authorization: `Bearer ${displayToken}` }
        }
      }
    },
    null,
    2
  );
  const stdioSnippet = JSON.stringify(
    {
      mcpServers: {
        'devsecops-hub': {
          command: 'python3',
          args: ['mcp/server.py', '--transport', 'stdio'],
          env: {
            DEVSECOPS_HUB_API_URL: 'http://127.0.0.1:8000',
            DEVSECOPS_HUB_TOKEN: displayToken
          }
        }
      }
    },
    null,
    2
  );

  if (!canManage) {
    return (
      <PageContainer>
        <Card>
          <CardHeader>
            <CardTitle className='flex items-center gap-2'>
              <IconShieldLock className='h-5 w-5' />
              {t('pagesD.mcp.forbiddenTitle')}
            </CardTitle>
            <CardDescription>
              {t('pagesD.mcp.forbiddenDescription')}
            </CardDescription>
          </CardHeader>
        </Card>
      </PageContainer>
    );
  }

  const searchTerm = search.trim().toLowerCase();
  const shownTokens = searchTerm
    ? tokens.filter((row: MCPTokenRow) => JSON.stringify(row).toLowerCase().includes(searchTerm))
    : tokens;

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div>
            <h1 className='text-2xl font-semibold tracking-tight'>{t('pagesD.mcp.title')}</h1>
            <p className='text-muted-foreground text-sm'>
              {t('pagesD.mcp.subtitle')}
            </p>
          </div>
          <Button
            onClick={() => {
              setCreatedToken(null);
              setIncludeTokenInPrompt(false);
              setName('');
              setScopes(['mcp:read']);
              setExpiresDays(30);
              setCreateOpen(true);
            }}
          >
            <IconPlus className='mr-1.5 h-4 w-4' />
            {t('pagesD.mcp.create')}
          </Button>
        </div>

        <ConnectCodingAgentCard
          workspaceSlug={me?.active_workspace?.slug ?? null}
          tokenPrefix={activeTokenPrefix}
        />

        <Card>
          <CardHeader>
            <CardTitle className='text-base'>{t('pagesD.mcp.listTitle')}</CardTitle>
            <CardDescription>
              {t('pagesD.mcp.listDescription')}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={t('flex.search.mcpTokens')}
              className='mb-2 max-w-sm'
            />
            <div className='overflow-x-auto rounded-md border'>
              <table className='w-full text-left text-sm'>
                <thead className='bg-muted/50 text-muted-foreground text-xs uppercase'>
                  <tr>
                    <th className='px-3 py-2'>{t('pagesD.mcp.col.name')}</th>
                    <th className='px-3 py-2'>{t('pagesD.mcp.col.prefix')}</th>
                    <th className='px-3 py-2'>{t('pagesD.mcp.col.scopes')}</th>
                    <th className='px-3 py-2'>{t('pagesD.mcp.col.status')}</th>
                    <th className='px-3 py-2'>{t('pagesD.mcp.col.expires')}</th>
                    <th className='px-3 py-2'>{t('pagesD.mcp.col.lastUsed')}</th>
                    <th className='px-3 py-2 text-right'>{t('pagesD.mcp.col.action')}</th>
                  </tr>
                </thead>
                <tbody className='divide-y'>
                  {loading ? (
                    <tr>
                      <td colSpan={7} className='text-muted-foreground px-3 py-8 text-center'>
                        {t('pagesD.mcp.loading')}
                      </td>
                    </tr>
                  ) : shownTokens.length === 0 ? (
                    <tr>
                      <td colSpan={7} className='text-muted-foreground px-3 py-8 text-center'>
                        {t('pagesD.mcp.empty')}
                      </td>
                    </tr>
                  ) : (
                    shownTokens.map((tok) => (
                      <tr key={tok.id}>
                        <td className='px-3 py-2.5 font-medium'>{tok.name}</td>
                        <td className='px-3 py-2.5 font-mono text-xs'>{tok.token_prefix}...</td>
                        <td className='px-3 py-2.5'>
                          <div className='flex flex-wrap gap-1'>
                            {tok.scopes.map((s) => (
                              <Badge key={s} variant='outline' className='font-mono text-[11px]'>
                                {s}
                              </Badge>
                            ))}
                          </div>
                        </td>
                        <td className='px-3 py-2.5'>
                          <Badge variant={tok.status === 'active' ? 'default' : 'destructive'}>
                            {tok.status}
                          </Badge>
                        </td>
                        <td className='text-muted-foreground px-3 py-2.5 font-mono text-xs'>
                          {tok.expires_at.slice(0, 10)}
                        </td>
                        <td className='text-muted-foreground px-3 py-2.5 font-mono text-xs'>
                          {tok.last_used_at
                            ? tok.last_used_at.slice(0, 16).replace('T', ' ')
                            : t('pagesD.mcp.never')}
                        </td>
                        <td className='px-3 py-2.5 text-right'>
                          {tok.status === 'active' && (
                            <Button
                              size='sm'
                              variant='destructive'
                              onClick={() => void handleRevoke(tok.id)}
                            >
                              <IconTrash className='mr-1 h-3.5 w-3.5' />
                              {t('pagesD.mcp.revoke')}
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>

        <Dialog open={createOpen} onOpenChange={setCreateOpen}>
          <DialogContent className='sm:max-w-xl'>
            <DialogHeader>
              <DialogTitle className='flex items-center gap-2'>
                <IconKey className='h-4 w-4' />
                {t('pagesD.mcp.dialog.title')}
              </DialogTitle>
              <DialogDescription>
                {createdToken
                  ? t('pagesD.mcp.dialog.descriptionCreated')
                  : t('pagesD.mcp.dialog.descriptionCreate')}
              </DialogDescription>
            </DialogHeader>

            {!createdToken ? (
              <div className='space-y-4'>
                <div className='grid gap-3 sm:grid-cols-2'>
                  <div className='space-y-1.5'>
                    <Label htmlFor='mcp-name'>{t('pagesD.mcp.dialog.tokenName')}</Label>
                    <Input
                      id='mcp-name'
                      placeholder={t('pagesD.mcp.dialog.tokenNamePlaceholder')}
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                    />
                  </div>
                  <div className='space-y-1.5'>
                    <Label htmlFor='mcp-exp'>{t('pagesD.mcp.dialog.expiresIn')}</Label>
                    <Input
                      id='mcp-exp'
                      type='number'
                      min={1}
                      max={365}
                      value={expiresDays}
                      onChange={(e) => setExpiresDays(Number(e.target.value))}
                    />
                  </div>
                </div>
                <div className='space-y-2'>
                  <Label>{t('pagesD.mcp.dialog.scopes')}</Label>
                  {SCOPE_OPTIONS.map((opt) => {
                    const cid = `scope-${opt.id.replace(':', '-')}`;
                    return (
                      <div
                        key={opt.id}
                        className='flex items-start gap-2.5 rounded-md border p-2.5'
                      >
                        <Checkbox
                          id={cid}
                          checked={scopes.includes(opt.id)}
                          onCheckedChange={() => toggleScope(opt.id)}
                        />
                        <Label htmlFor={cid} className='flex cursor-pointer flex-col items-start gap-0.5 text-xs'>
                          <span className='font-mono font-medium'>{opt.label}</span>
                          <span className='text-muted-foreground font-normal'>{t(opt.descKey)}</span>
                        </Label>
                      </div>
                    );
                  })}
                </div>
                <DialogFooter>
                  <Button variant='outline' onClick={() => setCreateOpen(false)}>
                    {t('common.cancel')}
                  </Button>
                  <Button onClick={() => void handleCreate()} disabled={creating}>
                    {creating ? t('pagesD.mcp.dialog.creating') : t('pagesD.mcp.dialog.generate')}
                  </Button>
                </DialogFooter>
              </div>
            ) : (
              <div className='space-y-4'>
                <div className='space-y-1.5'>
                  <Label htmlFor='mcp-plaintext-token'>{t('pagesD.mcp.dialog.plaintext')}</Label>
                  <div className='flex items-center gap-2'>
                    <Input
                      id='mcp-plaintext-token'
                      readOnly
                      value={createdToken}
                      className='font-mono text-xs'
                    />
                    <Button
                      size='sm'
                      variant='outline'
                      aria-label={t('pagesD.mcp.dialog.copyAria')}
                      onClick={() =>
                        copyText(
                          createdToken,
                          t('pagesD.mcp.toast.copied', { label: t('pagesD.mcp.copyLabel.token') })
                        )
                      }
                    >
                      <IconCopy className='h-4 w-4' />
                    </Button>
                  </div>
                </div>

                <div className='bg-muted/40 space-y-2.5 rounded-lg border p-3'>
                  <div className='flex flex-wrap items-center justify-between gap-2'>
                    <div className='flex items-center gap-2 text-xs font-medium'>
                      <IconTerminal2 className='h-4 w-4 text-amber-500' />
                      <span>{t('pagesD.mcp.dialog.quickConnect')}</span>
                    </div>
                    <Button
                      type='button'
                      size='sm'
                      variant='secondary'
                      onClick={handleCopyOneTimeAgentPrompt}
                    >
                      <IconCopy className='mr-1.5 h-3.5 w-3.5' />
                      {t('pagesD.mcp.dialog.copyPrompt')}
                    </Button>
                  </div>
                  <div className='flex items-center gap-2'>
                    <Checkbox
                      id='include-onetime-token'
                      checked={includeTokenInPrompt}
                      onCheckedChange={(v) => setIncludeTokenInPrompt(Boolean(v))}
                    />
                    <Label
                      htmlFor='include-onetime-token'
                      className='text-muted-foreground cursor-pointer text-xs font-normal'
                    >
                      {t('pagesD.mcp.dialog.includeToken')}
                    </Label>
                  </div>
                </div>

                <Tabs defaultValue='http'>
                  <TabsList className='w-full'>
                    <TabsTrigger value='http' className='flex-1'>
                      {t('pagesD.mcp.dialog.tabHttp')}
                    </TabsTrigger>
                    <TabsTrigger value='stdio' className='flex-1'>
                      {t('pagesD.mcp.dialog.tabStdio')}
                    </TabsTrigger>
                  </TabsList>
                  <TabsContent value='http' className='space-y-2'>
                    <pre className='bg-muted max-h-56 overflow-auto rounded-md p-3 font-mono text-xs'>
                      {httpSnippet}
                    </pre>
                    <Button
                      size='sm'
                      variant='outline'
                      onClick={() =>
                        copyText(
                          httpSnippet,
                          t('pagesD.mcp.toast.copied', { label: t('pagesD.mcp.copyLabel.http') })
                        )
                      }
                    >
                      <IconCopy className='mr-1.5 h-3.5 w-3.5' />
                      {t('pagesD.mcp.dialog.copyHttp')}
                    </Button>
                  </TabsContent>
                  <TabsContent value='stdio' className='space-y-2'>
                    <pre className='bg-muted max-h-56 overflow-auto rounded-md p-3 font-mono text-xs'>
                      {stdioSnippet}
                    </pre>
                    <Button
                      size='sm'
                      variant='outline'
                      onClick={() =>
                        copyText(
                          stdioSnippet,
                          t('pagesD.mcp.toast.copied', { label: t('pagesD.mcp.copyLabel.stdio') })
                        )
                      }
                    >
                      <IconCopy className='mr-1.5 h-3.5 w-3.5' />
                      {t('pagesD.mcp.dialog.copyStdio')}
                    </Button>
                  </TabsContent>
                </Tabs>
                <DialogFooter>
                  <Button onClick={() => setCreateOpen(false)}>{t('pagesD.mcp.dialog.done')}</Button>
                </DialogFooter>
              </div>
            )}
          </DialogContent>
        </Dialog>
      </div>
    </PageContainer>
  );
}
