'use client';

import { useCallback, useEffect, useState } from 'react';
import { IconCopy, IconKey, IconPlus, IconShieldLock, IconTerminal2, IconTrash } from '@tabler/icons-react';
import { toast } from 'sonner';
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

const SCOPE_OPTIONS: { id: MCPScope; label: string; desc: string }[] = [
  { id: 'mcp:read', label: 'mcp:read', desc: 'Read KPIs, findings, SBOMs, and scan runs' },
  { id: 'mcp:trigger', label: 'mcp:trigger', desc: 'Trigger scan-only CI runs (never deploys)' },
  { id: 'mcp:triage_propose', label: 'mcp:triage_propose', desc: 'Move findings to in_progress/resolved (no risk waiver)' }
];

function copyText(val: string, label: string) {
  void navigator.clipboard.writeText(val);
  toast.success(`Copied ${label}`);
}

export default function MCPTokensPage() {
  const { can, me } = usePermissions();
  const canManage = can('connectors:write');
  const [tokens, setTokens] = useState<MCPTokenRow[]>([]);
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
      toast.error('Provide a token name and at least one scope.');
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
      toast.error('Failed to create MCP token');
      return;
    }
    const body = await res.json();
    setCreatedToken(body.token ?? null);
    setIncludeTokenInPrompt(false);
    toast.success('Scoped MCP token created. Copy it now -- it will not be shown again.');
    void loadTokens();
  }

  async function handleRevoke(id: string) {
    const res = await apiFetch(`/api/v1/mcp-tokens/${id}`, { method: 'DELETE' }).catch(() => null);
    if (res?.ok) {
      toast.success('MCP token revoked immediately');
      void loadTokens();
    } else {
      toast.error('Failed to revoke MCP token');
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
    copyText(prompt, 'Agent Master Prompt');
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
              Owner / AppSec Only
            </CardTitle>
            <CardDescription>
              Scoped MCP tokens can only be managed by Workspace Owners or AppSec engineers.
            </CardDescription>
          </CardHeader>
        </Card>
      </PageContainer>
    );
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div>
            <h1 className='text-2xl font-semibold tracking-tight'>MCP &amp; API Tokens</h1>
            <p className='text-muted-foreground text-sm'>
              Issue least-privilege, SHA-256 hashed tokens for Cursor, Claude Code, Codex, and OpenCode via the thin-wrapper MCP server.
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
            Create MCP Token
          </Button>
        </div>

        <ConnectCodingAgentCard
          workspaceSlug={me?.active_workspace?.slug ?? null}
          tokenPrefix={activeTokenPrefix}
        />

        <Card>
          <CardHeader>
            <CardTitle className='text-base'>Scoped MCP Tokens</CardTitle>
            <CardDescription>
              Plaintext tokens are shown once at creation and stored strictly as SHA-256 hashes.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className='overflow-x-auto rounded-md border'>
              <table className='w-full text-left text-sm'>
                <thead className='bg-muted/50 text-muted-foreground text-xs uppercase'>
                  <tr>
                    <th className='px-3 py-2'>Name</th>
                    <th className='px-3 py-2'>Prefix</th>
                    <th className='px-3 py-2'>Scopes</th>
                    <th className='px-3 py-2'>Status</th>
                    <th className='px-3 py-2'>Expires At</th>
                    <th className='px-3 py-2'>Last Used</th>
                    <th className='px-3 py-2 text-right'>Action</th>
                  </tr>
                </thead>
                <tbody className='divide-y'>
                  {loading ? (
                    <tr>
                      <td colSpan={7} className='text-muted-foreground px-3 py-8 text-center'>
                        Loading tokens...
                      </td>
                    </tr>
                  ) : tokens.length === 0 ? (
                    <tr>
                      <td colSpan={7} className='text-muted-foreground px-3 py-8 text-center'>
                        No MCP tokens issued yet.
                      </td>
                    </tr>
                  ) : (
                    tokens.map((t) => (
                      <tr key={t.id}>
                        <td className='px-3 py-2.5 font-medium'>{t.name}</td>
                        <td className='px-3 py-2.5 font-mono text-xs'>{t.token_prefix}...</td>
                        <td className='px-3 py-2.5'>
                          <div className='flex flex-wrap gap-1'>
                            {t.scopes.map((s) => (
                              <Badge key={s} variant='outline' className='font-mono text-[11px]'>
                                {s}
                              </Badge>
                            ))}
                          </div>
                        </td>
                        <td className='px-3 py-2.5'>
                          <Badge variant={t.status === 'active' ? 'default' : 'destructive'}>
                            {t.status}
                          </Badge>
                        </td>
                        <td className='text-muted-foreground px-3 py-2.5 font-mono text-xs'>
                          {t.expires_at.slice(0, 10)}
                        </td>
                        <td className='text-muted-foreground px-3 py-2.5 font-mono text-xs'>
                          {t.last_used_at ? t.last_used_at.slice(0, 16).replace('T', ' ') : 'Never'}
                        </td>
                        <td className='px-3 py-2.5 text-right'>
                          {t.status === 'active' && (
                            <Button
                              size='sm'
                              variant='destructive'
                              onClick={() => void handleRevoke(t.id)}
                            >
                              <IconTrash className='mr-1 h-3.5 w-3.5' />
                              Revoke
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
                Create Scoped MCP Token
              </DialogTitle>
              <DialogDescription>
                {createdToken
                  ? 'Copy your token and mcp.json configuration below. Plaintext will not be displayed again.'
                  : 'Select least-privilege scopes and an expiration window for this IDE or AI agent.'}
              </DialogDescription>
            </DialogHeader>

            {!createdToken ? (
              <div className='space-y-4'>
                <div className='grid gap-3 sm:grid-cols-2'>
                  <div className='space-y-1.5'>
                    <Label htmlFor='mcp-name'>Token Name</Label>
                    <Input
                      id='mcp-name'
                      placeholder='e.g. cursor-local-dev'
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                    />
                  </div>
                  <div className='space-y-1.5'>
                    <Label htmlFor='mcp-exp'>Expires In (days)</Label>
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
                  <Label>Allowed Scopes</Label>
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
                          <span className='text-muted-foreground font-normal'>{opt.desc}</span>
                        </Label>
                      </div>
                    );
                  })}
                </div>
                <DialogFooter>
                  <Button variant='outline' onClick={() => setCreateOpen(false)}>
                    Cancel
                  </Button>
                  <Button onClick={() => void handleCreate()} disabled={creating}>
                    {creating ? 'Creating...' : 'Generate Token'}
                  </Button>
                </DialogFooter>
              </div>
            ) : (
              <div className='space-y-4'>
                <div className='space-y-1.5'>
                  <Label htmlFor='mcp-plaintext-token'>Plaintext Token (Shown Once)</Label>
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
                      aria-label='Copy plaintext MCP token'
                      onClick={() => copyText(createdToken, 'MCP token')}
                    >
                      <IconCopy className='h-4 w-4' />
                    </Button>
                  </div>
                </div>

                <div className='bg-muted/40 space-y-2.5 rounded-lg border p-3'>
                  <div className='flex flex-wrap items-center justify-between gap-2'>
                    <div className='flex items-center gap-2 text-xs font-medium'>
                      <IconTerminal2 className='h-4 w-4 text-amber-500' />
                      <span>Quick Connect Coding Agent</span>
                    </div>
                    <Button
                      type='button'
                      size='sm'
                      variant='secondary'
                      onClick={handleCopyOneTimeAgentPrompt}
                    >
                      <IconCopy className='mr-1.5 h-3.5 w-3.5' />
                      Copy Agent Prompt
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
                      Include this one-time token in prompt (off by default; keep in local env only)
                    </Label>
                  </div>
                </div>

                <Tabs defaultValue='http'>
                  <TabsList className='w-full'>
                    <TabsTrigger value='http' className='flex-1'>
                      Streamable HTTP
                    </TabsTrigger>
                    <TabsTrigger value='stdio' className='flex-1'>
                      stdio (Cursor / Claude Code / OpenCode)
                    </TabsTrigger>
                  </TabsList>
                  <TabsContent value='http' className='space-y-2'>
                    <pre className='bg-muted max-h-56 overflow-auto rounded-md p-3 font-mono text-xs'>
                      {httpSnippet}
                    </pre>
                    <Button
                      size='sm'
                      variant='outline'
                      onClick={() => copyText(httpSnippet, 'Streamable HTTP mcp.json')}
                    >
                      <IconCopy className='mr-1.5 h-3.5 w-3.5' />
                      Copy mcp.json (HTTP)
                    </Button>
                  </TabsContent>
                  <TabsContent value='stdio' className='space-y-2'>
                    <pre className='bg-muted max-h-56 overflow-auto rounded-md p-3 font-mono text-xs'>
                      {stdioSnippet}
                    </pre>
                    <Button
                      size='sm'
                      variant='outline'
                      onClick={() => copyText(stdioSnippet, 'stdio mcp.json')}
                    >
                      <IconCopy className='mr-1.5 h-3.5 w-3.5' />
                      Copy mcp.json (stdio)
                    </Button>
                  </TabsContent>
                </Tabs>
                <DialogFooter>
                  <Button onClick={() => setCreateOpen(false)}>Done</Button>
                </DialogFooter>
              </div>
            )}
          </DialogContent>
        </Dialog>
      </div>
    </PageContainer>
  );
}
