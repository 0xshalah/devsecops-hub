'use client';

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { IconCircleCheck as CheckCircle2, IconCopy as Copy, IconExternalLink as ExternalLink, IconPackage as Package, IconSearch as Search, IconShieldExclamation as ShieldAlert, IconShieldCheck as ShieldCheck, IconShieldQuestion as ShieldQuestion } from '@tabler/icons-react';
import { toast } from 'sonner';
import { EvidenceExportMenu } from '@/components/evidence-export-menu';
import PageContainer from '@/components/layout/page-container';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet';
import { Switch } from '@/components/ui/switch';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { apiFetch } from '@/lib/auth-client';

interface SearchItem {
  match_type: 'cve' | 'component';
  cve_id?: string;
  service_id: string;
  service_name: string;
  component_name: string;
  version: string;
  purl: string;
  ecosystem: string;
  license_expression: string | null;
  artifact_digest: string;
  epss_score: number;
  in_kev: boolean;
  severity?: string;
}

interface SBOMDoc {
  id: string;
  service_id: string;
  service_name: string;
  format: string;
  spec_version: string;
  tool_name: string;
  tool_version: string;
  artifact_digest: string;
  git_sha: string;
  component_count: number;
  created_at: string | null;
}

interface SBOMDocDetail extends SBOMDoc {
  components: {
    id: string;
    name: string;
    version: string;
    purl: string;
    ecosystem: string;
    license_expression: string | null;
    is_direct: boolean;
  }[];
}

interface AttestationItem {
  id: string;
  service_id: string;
  service_name: string;
  image_ref: string;
  image_digest: string;
  verification_status: 'verified' | 'failed' | 'unverified' | 'unsigned';
  signature_type: string;
  signer_identity: string | null;
  oidc_issuer: string | null;
  rekor_log_index: number | null;
  predicate_types: string[];
  verified_at: string | null;
  created_at: string | null;
}

function shortDigest(d: string) {
  if (!d) return 'â€”';
  return d.length > 22 ? `${d.slice(0, 19)}...` : d;
}

function copyText(val: string, label: string) {
  if (!val) return;
  void navigator.clipboard.writeText(val);
  toast.success(`Copied ${label}`);
}

export default function SupplyChainPage() {
  const searchParams = useSearchParams();
  const initialTab = searchParams.get('tab') || 'search';
  const [activeTab, setActiveTab] = useState(initialTab);

  // Search tab state
  const [query, setQuery] = useState('');
  const [ecosystem, setEcosystem] = useState('');
  const [kevOnly, setKevOnly] = useState(false);
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchItems, setSearchItems] = useState<SearchItem[]>([]);

  // Inventory tab state
  const [docs, setDocs] = useState<SBOMDoc[]>([]);
  const [docsLoading, setDocsLoading] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [selectedDoc, setSelectedDoc] = useState<SBOMDocDetail | null>(null);

  // Attestations tab state
  const [attestations, setAttestations] = useState<AttestationItem[]>([]);
  const [attSummary, setAttSummary] = useState({ total: 0, verified: 0, failed: 0, unverified: 0, unsigned: 0 });
  const [attLoading, setAttLoading] = useState(false);

  const runSearch = useCallback(async () => {
    setSearchLoading(true);
    const params = new URLSearchParams();
    if (query.trim()) params.set('q', query.trim());
    if (ecosystem) params.set('ecosystem', ecosystem);
    if (kevOnly) params.set('kev_only', 'true');
    const res = await apiFetch(`/api/v1/sbom/search?${params.toString()}`).catch(() => null);
    if (res?.ok) {
      const body = await res.json();
      setSearchItems(body.items ?? []);
    }
    setSearchLoading(false);
  }, [ecosystem, kevOnly, query]);

  const loadDocs = useCallback(async () => {
    setDocsLoading(true);
    const res = await apiFetch('/api/v1/sbom/documents').catch(() => null);
    if (res?.ok) {
      const body = await res.json();
      setDocs(body.items ?? []);
    }
    setDocsLoading(false);
  }, []);

  const loadAttestations = useCallback(async () => {
    setAttLoading(true);
    const res = await apiFetch('/api/v1/attestations').catch(() => null);
    if (res?.ok) {
      const body = await res.json();
      setAttestations(body.items ?? []);
      if (body.summary) setAttSummary(body.summary);
    }
    setAttLoading(false);
  }, []);

  useEffect(() => {
    void runSearch();
    void loadDocs();
    void loadAttestations();
  }, [loadAttestations, loadDocs, runSearch]);

  async function openDocDrawer(docId: string) {
    setDrawerOpen(true);
    setSelectedDoc(null);
    const res = await apiFetch(`/api/v1/sbom/documents/${docId}`).catch(() => null);
    if (res?.ok) {
      setSelectedDoc(await res.json());
    }
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div>
            <h1 className='text-2xl font-semibold tracking-tight'>Supply Chain &amp; SBOM</h1>
            <p className='text-muted-foreground text-sm'>
              Cross-service CVE/package search, CycloneDX &amp; SPDX inventory, and Cosign digest verification.
            </p>
          </div>
          <EvidenceExportMenu windowKey='30d' />
        </div>

        <Tabs value={activeTab} onValueChange={setActiveTab} className='space-y-4'>
          <TabsList>
            <TabsTrigger value='search'>Cross-Service CVE &amp; Package Search</TabsTrigger>
            <TabsTrigger value='inventory'>SBOM Inventory ({docs.length})</TabsTrigger>
            <TabsTrigger value='attestations'>Cosign Attestations ({attSummary.total})</TabsTrigger>
          </TabsList>

          {/* Tab 1: Cross-Service CVE & Package Search */}
          <TabsContent value='search' className='space-y-4'>
            <Card>
              <CardHeader className='pb-3'>
                <CardTitle className='text-base'>Search Across Microservices</CardTitle>
                <CardDescription>Query by CVE ID, package name, or PURL to locate impacted services and artifact digests.</CardDescription>
              </CardHeader>
              <CardContent className='space-y-4'>
                <form
                  className='flex flex-wrap items-center gap-3'
                  onSubmit={(e) => {
                    e.preventDefault();
                    void runSearch();
                  }}
                >
                  <div className='relative min-w-[260px] flex-1'>
                    <Search className='text-muted-foreground absolute top-2.5 left-2.5 h-4 w-4' />
                    <Input
                      value={query}
                      onChange={(e) => setQuery(e.target.value)}
                      placeholder='CVE-2026-... or pkg:npm/lodash'
                      className='pl-8'
                    />
                  </div>
                  <select
                    aria-label='Filter by ecosystem'
                    value={ecosystem}
                    onChange={(e) => setEcosystem(e.target.value)}
                    className='bg-background h-9 rounded-md border px-3 text-sm'
                  >
                    <option value=''>All Ecosystems</option>
                    {['npm', 'pypi', 'golang', 'maven', 'apk', 'deb', 'cargo', 'oci'].map((eco) => (
                      <option key={eco} value={eco}>{eco}</option>
                    ))}
                  </select>
                  <div className='flex items-center gap-2'>
                    <Switch id='sbom-kev-only' checked={kevOnly} onCheckedChange={setKevOnly} />
                    <Label htmlFor='sbom-kev-only' className='text-xs'>KEV Only</Label>
                  </div>
                  <Button type='submit' size='sm' disabled={searchLoading}>
                    {searchLoading ? 'Searching...' : 'Search'}
                  </Button>
                </form>

                <div className='overflow-x-auto rounded-md border'>
                  <table className='w-full text-left text-sm'>
                    <thead className='bg-muted/50 text-muted-foreground text-xs uppercase'>
                      <tr>
                        <th className='px-3 py-2'>Service</th>
                        <th className='px-3 py-2'>Package / Component</th>
                        <th className='px-3 py-2'>Ecosystem &amp; License</th>
                        <th className='px-3 py-2'>Artifact Digest</th>
                        <th className='px-3 py-2'>Risk Intel</th>
                        <th className='px-3 py-2 text-right'>Findings</th>
                      </tr>
                    </thead>
                    <tbody className='divide-y'>
                      {searchItems.length === 0 ? (
                        <tr>
                          <td colSpan={6} className='text-muted-foreground px-3 py-8 text-center text-sm'>
                            No matching SBOM components or CVE correlations found.
                          </td>
                        </tr>
                      ) : (
                        searchItems.map((item, idx) => (
                          <tr key={`${item.service_id}-${item.purl || item.component_name}-${idx}`} className='hover:bg-muted/30'>
                            <td className='px-3 py-2.5 font-medium'>{item.service_name}</td>
                            <td className='px-3 py-2.5'>
                              <div className='font-medium'>{item.component_name} <span className='text-muted-foreground font-mono text-xs'>{item.version}</span></div>
                              {item.purl && <div className='text-muted-foreground max-w-[300px] truncate font-mono text-xs'>{item.purl}</div>}
                            </td>
                            <td className='px-3 py-2.5'>
                              <Badge variant='outline' className='mr-1.5 text-xs'>{item.ecosystem}</Badge>
                              <span className='text-muted-foreground text-xs'>{item.license_expression || 'Unknown'}</span>
                            </td>
                            <td className='px-3 py-2.5 font-mono text-xs'>
                              {item.artifact_digest ? (
                                <button type='button' onClick={() => copyText(item.artifact_digest, 'digest')} className='hover:text-foreground text-muted-foreground inline-flex items-center gap-1'>
                                  {shortDigest(item.artifact_digest)}
                                  <Copy className='h-3 w-3' />
                                </button>
                              ) : 'â€”'}
                            </td>
                            <td className='px-3 py-2.5'>
                              <div className='flex items-center gap-1.5'>
                                {item.in_kev && <Badge variant='destructive' className='text-xs'>KEV</Badge>}
                                {item.epss_score > 0 && (
                                  <Badge variant='secondary' className='font-mono text-xs'>EPSS {(item.epss_score * 100).toFixed(1)}%</Badge>
                                )}
                                {!item.in_kev && item.epss_score === 0 && <span className='text-muted-foreground text-xs'>â€”</span>}
                              </div>
                            </td>
                            <td className='px-3 py-2.5 text-right'>
                              <Link href={`/dashboard/findings?service_id=${item.service_id}&status=open`} className='text-primary inline-flex items-center gap-1 text-xs hover:underline'>
                                Drill down <ExternalLink className='h-3 w-3' />
                              </Link>
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          </TabsContent>

          {/* Tab 2: SBOM Inventory */}
          <TabsContent value='inventory'>
            <Card>
              <CardHeader>
                <CardTitle className='text-base'>Ingested SBOM Documents</CardTitle>
                <CardDescription>Click any SBOM document to inspect its parsed components and license expressions.</CardDescription>
              </CardHeader>
              <CardContent>
                <div className='overflow-x-auto rounded-md border'>
                  <table className='w-full text-left text-sm'>
                    <thead className='bg-muted/50 text-muted-foreground text-xs uppercase'>
                      <tr>
                        <th className='px-3 py-2'>Service</th>
                        <th className='px-3 py-2'>Format</th>
                        <th className='px-3 py-2'>Generator Tool</th>
                        <th className='px-3 py-2'>Components</th>
                        <th className='px-3 py-2'>Artifact Digest</th>
                        <th className='px-3 py-2'>Ingested</th>
                      </tr>
                    </thead>
                    <tbody className='divide-y'>
                      {docsLoading ? (
                        <tr><td colSpan={6} className='text-muted-foreground px-3 py-8 text-center'>Loading SBOM inventory...</td></tr>
                      ) : docs.length === 0 ? (
                        <tr><td colSpan={6} className='text-muted-foreground px-3 py-8 text-center'>No SBOM documents ingested yet.</td></tr>
                      ) : (
                        docs.map((doc) => (
                          <tr key={doc.id} onClick={() => void openDocDrawer(doc.id)} className='hover:bg-muted/40 cursor-pointer'>
                            <td className='px-3 py-2.5 font-medium'>{doc.service_name}</td>
                            <td className='px-3 py-2.5'>
                              <Badge variant='outline' className='uppercase'>{doc.format} {doc.spec_version}</Badge>
                            </td>
                            <td className='text-muted-foreground px-3 py-2.5 text-xs'>{doc.tool_name || 'â€”'} {doc.tool_version}</td>
                            <td className='px-3 py-2.5 font-mono text-xs'>{doc.component_count}</td>
                            <td className='px-3 py-2.5 font-mono text-xs' onClick={(e) => e.stopPropagation()}>
                              {doc.artifact_digest ? (
                                <button type='button' onClick={() => copyText(doc.artifact_digest, 'artifact digest')} className='hover:text-foreground text-muted-foreground inline-flex items-center gap-1'>
                                  {shortDigest(doc.artifact_digest)} <Copy className='h-3 w-3' />
                                </button>
                              ) : 'â€”'}
                            </td>
                            <td className='text-muted-foreground px-3 py-2.5 text-xs'>
                              {doc.created_at ? doc.created_at.slice(0, 16).replace('T', ' ') : 'â€”'}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          </TabsContent>

          {/* Tab 3: Cosign Attestations */}
          <TabsContent value='attestations' className='space-y-4'>
            <div className='grid gap-3 sm:grid-cols-3'>
              <Card><CardHeader className='pb-2'><CardDescription>Verified Digests</CardDescription><CardTitle className='text-2xl text-emerald-600 tabular-nums'>{attSummary.verified}</CardTitle></CardHeader></Card>
              <Card><CardHeader className='pb-2'><CardDescription>Failed Verification</CardDescription><CardTitle className='text-destructive text-2xl tabular-nums'>{attSummary.failed}</CardTitle></CardHeader></Card>
              <Card><CardHeader className='pb-2'><CardDescription>Unsigned / Unverified</CardDescription><CardTitle className='text-2xl text-amber-600 tabular-nums'>{attSummary.unsigned + attSummary.unverified}</CardTitle></CardHeader></Card>
            </div>

            <Card>
              <CardHeader>
                <CardTitle className='text-base'>Cosign &amp; Sigstore Digest Viewer</CardTitle>
                <CardDescription>Immutable container digests bound to Fulcio signer identities, OIDC issuers, and Rekor transparency logs.</CardDescription>
              </CardHeader>
              <CardContent className='space-y-3'>
                {attLoading ? (
                  <div className='text-muted-foreground py-8 text-center text-sm'>Loading Cosign attestations...</div>
                ) : attestations.length === 0 ? (
                  <div className='text-muted-foreground py-8 text-center text-sm'>No Cosign attestations recorded yet.</div>
                ) : (
                  attestations.map((att) => (
                    <div key={att.id} className='flex flex-col gap-2 rounded-lg border p-4'>
                      <div className='flex flex-wrap items-center justify-between gap-2'>
                        <div className='flex items-center gap-2'>
                          <span className='font-medium'>{att.service_name}</span>
                          <span className='text-muted-foreground font-mono text-xs'>{att.image_ref}</span>
                        </div>
                        {att.verification_status === 'verified' ? (
                          <Badge className='bg-emerald-600 text-white hover:bg-emerald-600'><ShieldCheck className='mr-1 h-3 w-3' />Verified</Badge>
                        ) : att.verification_status === 'failed' ? (
                          <Badge variant='destructive'><ShieldAlert className='mr-1 h-3 w-3' />Failed</Badge>
                        ) : (
                          <Badge variant='outline' className='border-amber-500/50 text-amber-600'><ShieldQuestion className='mr-1 h-3 w-3' />{att.verification_status}</Badge>
                        )}
                      </div>
                      <div className='flex flex-wrap items-center gap-x-4 gap-y-1 text-xs'>
                        <button type='button' onClick={() => copyText(att.image_digest, 'image digest')} className='text-muted-foreground hover:text-foreground inline-flex items-center gap-1 font-mono'>
                          {att.image_digest} <Copy className='h-3 w-3' />
                        </button>
                        {att.rekor_log_index !== null && (
                          <span className='text-muted-foreground font-mono'>Rekor #{att.rekor_log_index}</span>
                        )}
                      </div>
                      <div className='text-muted-foreground grid gap-1 text-xs sm:grid-cols-2'>
                        <div><span className='font-medium'>Signer:</span> {att.signer_identity || 'â€”'}</div>
                        <div><span className='font-medium'>OIDC Issuer:</span> {att.oidc_issuer || 'â€”'}</div>
                      </div>
                      {att.predicate_types.length > 0 && (
                        <div className='flex flex-wrap gap-1.5 pt-1'>
                          {att.predicate_types.map((pt) => (
                            <Badge key={pt} variant='secondary' className='font-mono text-[11px]'>
                              <CheckCircle2 className='mr-1 h-3 w-3' />
                              {pt.includes('slsa') ? 'SLSA Provenance' : pt.includes('cyclonedx') || pt.includes('spdx') ? 'SBOM Attestation' : pt}
                            </Badge>
                          ))}
                        </div>
                      )}
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>

        <Sheet open={drawerOpen} onOpenChange={setDrawerOpen}>
          <SheetContent className='w-full overflow-y-auto sm:max-w-xl'>
            <SheetHeader>
              <SheetTitle className='flex items-center gap-2'>
                <Package className='h-4 w-4' />
                {selectedDoc ? `${selectedDoc.service_name} (${selectedDoc.format.toUpperCase()} ${selectedDoc.spec_version})` : 'Loading SBOM...'}
              </SheetTitle>
              <SheetDescription>
                {selectedDoc ? `${selectedDoc.component_count} components Â· Digest: ${shortDigest(selectedDoc.artifact_digest)}` : 'Fetching component list...'}
              </SheetDescription>
            </SheetHeader>
            {selectedDoc && (
              <div className='mt-4 space-y-2'>
                {selectedDoc.components.map((c) => (
                  <div key={c.id} className='flex items-start justify-between gap-2 rounded-md border p-2.5 text-xs'>
                    <div className='min-w-0'>
                      <div className='font-medium'>{c.name} <span className='text-muted-foreground font-mono'>{c.version}</span></div>
                      {c.purl && <div className='text-muted-foreground truncate font-mono text-[11px]'>{c.purl}</div>}
                    </div>
                    <div className='flex shrink-0 items-center gap-1'>
                      <Badge variant='outline'>{c.ecosystem}</Badge>
                      {c.license_expression && <Badge variant='secondary'>{c.license_expression}</Badge>}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </SheetContent>
        </Sheet>
      </div>
    </PageContainer>
  );
}
