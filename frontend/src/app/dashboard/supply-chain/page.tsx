'use client';

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import {
  IconCircleCheck as CheckCircle2,
  IconCopy as Copy,
  IconExternalLink as ExternalLink,
  IconPackage as Package,
  IconSearch as Search,
  IconShieldExclamation as ShieldAlert,
  IconShieldCheck as ShieldCheck,
  IconShieldQuestion as ShieldQuestion,
  IconTrash as Trash2,
  IconUpload as Upload
} from '@tabler/icons-react';
import { toast } from 'sonner';
import { AccessRestricted } from '@/components/access-restricted';
import { EvidenceExportMenu } from '@/components/evidence-export-menu';
import { useOptionalI18n } from '@/components/i18n/locale-provider';
import PageContainer from '@/components/layout/page-container';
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
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet';
import { Switch } from '@/components/ui/switch';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { apiFetch } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

const MAX_UPLOAD_BYTES = 18 * 1024 * 1024;
const SHA256_DIGEST_RE = /^sha256:[a-f0-9]{64}$/;

interface ServiceChoice {
  id: string;
  name: string;
}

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
  if (!d) return '-';
  return d.length > 22 ? `${d.slice(0, 19)}...` : d;
}

export default function SupplyChainPage() {
  const { t } = useOptionalI18n();
  const searchParams = useSearchParams();
  const { can, loading: permLoading } = usePermissions();
  const canRead = can('sbom:read');
  const canWrite = can('sbom:write');
  const canDelete = can('records:delete');

  function copyValue(val: string, label: string) {
    if (!val) return;
    void navigator.clipboard.writeText(val);
    toast.success(t('pagesC.supplyChain.toast.copied', { label }));
  }

  async function archiveSupplyRecord(type: 'sbom' | 'attestation', id: string, label: string) {
    if (!window.confirm(t('flex.supply.archiveConfirm', { name: label }))) return;
    const res = await apiFetch(`/api/v1/records/${type}/${id}`, { method: 'DELETE' }).catch(() => null);
    if (!res?.ok) {
      toast.error(t('flex.supply.archiveFailed'));
      return;
    }
    toast.success(t('flex.supply.archived', { name: label }));
    if (type === 'sbom') void loadDocs();
    else void loadAttestations();
  }

  const initialTab = searchParams.get('tab') || 'search';
  const [activeTab, setActiveTab] = useState(initialTab);
  const [supplyViews, setSupplyViews] = useState<Array<{ id: string; name: string; query: Record<string, string> }>>([]);
  const [supplyViewName, setSupplyViewName] = useState('');
  const [selectedSupplyView, setSelectedSupplyView] = useState('');
  const [services, setServices] = useState<ServiceChoice[]>([]);

  // Search tab state
  const [query, setQuery] = useState('');
  const [ecosystem, setEcosystem] = useState('');
  const [kevOnly, setKevOnly] = useState(false);
  const [licenseFilter, setLicenseFilter] = useState('');
  const [serviceFilter, setServiceFilter] = useState('');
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
  const [attServiceFilter, setAttServiceFilter] = useState('');
  const [attStatusFilter, setAttStatusFilter] = useState('');
  const [attDigestFilter, setAttDigestFilter] = useState('');

  // Upload SBOM modal state
  const [sbomOpen, setSbomOpen] = useState(false);
  const [sbomServiceId, setSbomServiceId] = useState('');
  const [sbomDigest, setSbomDigest] = useState('');
  const [sbomFile, setSbomFile] = useState<File | null>(null);
  const [sbomUploading, setSbomUploading] = useState(false);

  // Record Attestation modal state
  const [attOpen, setAttOpen] = useState(false);
  const [attServiceId, setAttServiceId] = useState('');
  const [attImageRef, setAttImageRef] = useState('');
  const [attImageDigest, setAttImageDigest] = useState('');
  const [attStatus, setAttStatus] = useState<'verified' | 'failed' | 'unverified' | 'unsigned'>('verified');
  const [attSigner, setAttSigner] = useState('');
  const [attIssuer, setAttIssuer] = useState('https://token.actions.githubusercontent.com');
  const [attRekorIdx, setAttRekorIdx] = useState('');
  const [attSaving, setAttSaving] = useState(false);

  const runSearch = useCallback(async () => {
    setSearchLoading(true);
    const params = new URLSearchParams();
    if (query.trim()) params.set('q', query.trim());
    if (ecosystem) params.set('ecosystem', ecosystem);
    if (kevOnly) params.set('kev_only', 'true');
    if (licenseFilter.trim()) params.set('license', licenseFilter.trim());
    if (serviceFilter) params.set('service_id', serviceFilter);
    const res = await apiFetch(`/api/v1/sbom/search?${params.toString()}`).catch(() => null);
    if (res?.ok) {
      const body = await res.json();
      setSearchItems(body.items ?? []);
    }
    setSearchLoading(false);
  }, [ecosystem, kevOnly, query, licenseFilter, serviceFilter]);

  const loadDocs = useCallback(async () => {
    setDocsLoading(true);
    const res = await apiFetch('/api/v1/sbom/documents').catch(() => null);
    if (res?.ok) {
      const body = await res.json();
      setDocs(body.items ?? []);
    }
    setDocsLoading(false);
  }, []);

  const loadAttestations = useCallback(async (override?: { service?: string; status?: string; digest?: string }) => {
    const service = override?.service ?? attServiceFilter;
    const status = override?.status ?? attStatusFilter;
    const digest = override?.digest ?? attDigestFilter;
    setAttLoading(true);
    const params = new URLSearchParams();
    if (service) params.set('service_id', service);
    if (status) params.set('verification_status', status);
    if (digest.trim()) params.set('image_digest', digest.trim());
    const qs = params.toString();
    const res = await apiFetch(`/api/v1/attestations${qs ? `?${qs}` : ''}`).catch(() => null);
    if (res?.ok) {
      const body = await res.json();
      setAttestations(body.items ?? []);
      if (body.summary) setAttSummary(body.summary);
    }
    setAttLoading(false);
  }, [attDigestFilter, attServiceFilter, attStatusFilter]);

  function resetAttestationFilters() {
    setAttServiceFilter('');
    setAttStatusFilter('');
    setAttDigestFilter('');
    void loadAttestations({ service: '', status: '', digest: '' });
  }

  useEffect(() => {
    if (permLoading || !canRead) return;
    let active = true;
    void Promise.all([
      apiFetch('/api/v1/sbom/search').catch(() => null),
      apiFetch('/api/v1/sbom/documents').catch(() => null),
      apiFetch('/api/v1/attestations').catch(() => null),
      apiFetch('/api/v1/services').catch(() => null)
    ]).then(async ([searchRes, docsRes, attRes, svcRes]) => {
      if (!active) return;
      if (searchRes?.ok) {
        const b = await searchRes.json();
        if (active) setSearchItems(b.items ?? []);
      }
      if (docsRes?.ok) {
        const b = await docsRes.json();
        if (active) setDocs(b.items ?? []);
      }
      if (attRes?.ok) {
        const b = await attRes.json();
        if (active) {
          setAttestations(b.items ?? []);
          if (b.summary) setAttSummary(b.summary);
        }
      }
      if (svcRes?.ok) {
        const b = await svcRes.json();
        const list: ServiceChoice[] = Array.isArray(b.items) ? b.items : [];
        if (active) {
          setServices(list);
          if (list.length > 0) {
            setSbomServiceId((cur) => cur || list[0].id);
            setAttServiceId((cur) => cur || list[0].id);
          }
        }
      }
    });
    return () => {
      active = false;
    };
  }, [permLoading, canRead]);

  useEffect(() => {
    if (permLoading || !canRead) return;
    let active = true;
    void apiFetch('/api/v1/views?scope=supply_chain')
      .then(async (res) => {
        if (!active || !res.ok) return;
        const body = await res.json();
        if (active) setSupplyViews(Array.isArray(body.items) ? body.items : []);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [permLoading, canRead]);

  if (permLoading) {
    return <PageContainer><div className='p-6 text-sm text-muted-foreground'>{t('pagesC.common.loadingPermissions')}</div></PageContainer>;
  }
  if (!canRead) {
    return <AccessRestricted requiredPermission='sbom:read' />;
  }

  async function saveSupplyView() {
    if (!supplyViewName.trim()) return;
    const res = await apiFetch('/api/v1/views', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: supplyViewName.trim(),
        scope: 'supply_chain',
        query: {
          tab: activeTab,
          q: query,
          ecosystem,
          kev_only: kevOnly ? 'true' : '',
          license: licenseFilter,
          service_id: serviceFilter,
          att_service: attServiceFilter,
          att_status: attStatusFilter,
          att_digest: attDigestFilter
        }
      })
    }).catch(() => null);
    if (!res?.ok) {
      toast.error(t('flex.supply.views.saveFailed'));
      return;
    }
    const created = await res.json();
    setSupplyViews((prev) => [...prev, created]);
    setSupplyViewName('');
    toast.success(t('flex.supply.views.saved'));
  }

  async function applySupplyView(id: string) {
    setSelectedSupplyView(id);
    const view = supplyViews.find((item) => item.id === id);
    if (!view) return;
    const q = view.query;
    const tab = q.tab || 'search';
    setActiveTab(tab);
    setQuery(q.q ?? '');
    setEcosystem(q.ecosystem ?? '');
    setKevOnly(q.kev_only === 'true');
    setLicenseFilter(q.license ?? '');
    setServiceFilter(q.service_id ?? '');
    setAttServiceFilter(q.att_service ?? '');
    setAttStatusFilter(q.att_status ?? '');
    setAttDigestFilter(q.att_digest ?? '');
    const params = new URLSearchParams();
    for (const key of ['q', 'ecosystem', 'license', 'service_id']) {
      if (q[key]) params.set(key, q[key]);
    }
    if (q.kev_only === 'true') params.set('kev_only', 'true');
    const res = await apiFetch(`/api/v1/sbom/search?${params.toString()}`).catch(() => null);
    if (res?.ok) setSearchItems((await res.json()).items ?? []);
    void loadAttestations({
      service: q.att_service ?? '',
      status: q.att_status ?? '',
      digest: q.att_digest ?? ''
    });
  }

  async function deleteSupplyView(id: string) {
    const res = await apiFetch(`/api/v1/views/${id}`, { method: 'DELETE' }).catch(() => null);
    if (!res?.ok) {
      toast.error(t('flex.supply.views.deleteFailed'));
      return;
    }
    setSupplyViews((prev) => prev.filter((item) => item.id !== id));
    if (selectedSupplyView === id) setSelectedSupplyView('');
  }

  async function openDocDrawer(docId: string) {
    setDrawerOpen(true);
    setSelectedDoc(null);
    const res = await apiFetch(`/api/v1/sbom/documents/${docId}`).catch(() => null);
    if (res?.ok) {
      setSelectedDoc(await res.json());
    }
  }

  async function handleUploadSbom(e: React.SyntheticEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!canWrite || !sbomServiceId.trim() || !sbomFile) return;
    if (sbomFile.size > MAX_UPLOAD_BYTES) {
      toast.error(t('pagesC.supplyChain.toast.fileTooLarge'));
      return;
    }
    const cleanDigest = sbomDigest.trim().toLowerCase();
    if (cleanDigest && !SHA256_DIGEST_RE.test(cleanDigest)) {
      toast.error(t('pagesC.supplyChain.toast.digestInvalid'));
      return;
    }
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(await sbomFile.text()) as Record<string, unknown>;
    } catch {
      toast.error(t('pagesC.supplyChain.toast.invalidJson'));
      return;
    }
    const isCycloneDx = parsed.bomFormat === 'CycloneDX';
    const isSpdx = typeof parsed.spdxVersion === 'string' && parsed.spdxVersion.startsWith('SPDX-2.');
    if (!isCycloneDx && !isSpdx) {
      toast.error(t('pagesC.supplyChain.toast.invalidFormat'));
      return;
    }

    setSbomUploading(true);
    const res = await apiFetch('/api/v1/ingest/sbom', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        service_id: sbomServiceId.trim(),
        artifact_digest: cleanDigest,
        sbom: parsed
      })
    }).catch(() => null);
    setSbomUploading(false);
    if (!res?.ok) {
      const err = res ? await res.json().catch(() => ({})) : {};
      toast.error(err.detail || t('pagesC.supplyChain.toast.ingestFailed'));
      return;
    }
    const data = await res.json().catch(() => ({}));
    const count = Number(data.component_count ?? 0);
    toast.success(t('pagesC.supplyChain.toast.ingestSuccess', { count }));
    setSbomOpen(false);
    setSbomFile(null);
    setSbomDigest('');
    void loadDocs();
    void runSearch();
  }

  async function handleRecordAttestation(e: React.SyntheticEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!canWrite || !attServiceId.trim() || !attImageRef.trim()) return;
    const cleanDigest = attImageDigest.trim().toLowerCase();
    if (!SHA256_DIGEST_RE.test(cleanDigest)) {
      toast.error(t('pagesC.supplyChain.toast.imageDigestInvalid'));
      return;
    }
    const parsedRekor = attRekorIdx.trim() ? Number(attRekorIdx.trim()) : null;
    if (parsedRekor !== null && (!Number.isInteger(parsedRekor) || parsedRekor < 0)) {
      toast.error(t('pagesC.supplyChain.toast.rekorInvalid'));
      return;
    }

    setAttSaving(true);
    const res = await apiFetch('/api/v1/ingest/attestation', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        service_id: attServiceId.trim(),
        image_ref: attImageRef.trim(),
        image_digest: cleanDigest,
        verification_status: attStatus,
        signer_identity: attSigner.trim() || null,
        oidc_issuer: attIssuer.trim() || null,
        rekor_log_index: parsedRekor
      })
    }).catch(() => null);
    setAttSaving(false);
    if (!res?.ok) {
      const err = res ? await res.json().catch(() => ({})) : {};
      toast.error(err.detail || t('pagesC.supplyChain.toast.recordFailed'));
      return;
    }
    toast.success(t('pagesC.supplyChain.toast.recordSuccess'));
    setAttOpen(false);
    setAttImageRef('');
    setAttImageDigest('');
    setAttSigner('');
    setAttRekorIdx('');
    void loadAttestations();
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div>
            <h1 className='text-2xl font-semibold tracking-tight'>{t('pagesC.supplyChain.title')}</h1>
            <p className='text-muted-foreground text-sm'>{t('pagesC.supplyChain.description')}</p>
          </div>
          <div className='flex flex-wrap items-center gap-2'>
            {canWrite && (
              <>
                <Button size='sm' variant='outline' onClick={() => setSbomOpen(true)}>
                  <Upload className='mr-1.5 h-4 w-4' />
                  {t('pagesC.supplyChain.actions.uploadSbom')}
                </Button>
                <Button size='sm' variant='outline' onClick={() => setAttOpen(true)}>
                  <ShieldCheck className='mr-1.5 h-4 w-4' />
                  {t('pagesC.supplyChain.actions.recordAttestation')}
                </Button>
              </>
            )}
            <EvidenceExportMenu windowKey='30d' />
          </div>
        </div>

        <Tabs value={activeTab} onValueChange={setActiveTab} className='space-y-4'>
          <div className='flex flex-wrap items-center gap-2'>
            {supplyViews.length > 0 && (
              <select
                aria-label={t('flex.supply.views.label')}
                value={selectedSupplyView}
                onChange={(e) => e.target.value && void applySupplyView(e.target.value)}
                className='border-input bg-background h-8 rounded-md border px-2 text-sm'
              >
                <option value=''>{t('flex.supply.views.label')}</option>
                {supplyViews.map((view) => (
                  <option key={view.id} value={view.id}>{view.name}</option>
                ))}
              </select>
            )}
            {canWrite && (
              <>
                <Input
                  value={supplyViewName}
                  onChange={(e) => setSupplyViewName(e.target.value)}
                  placeholder={t('flex.supply.views.namePlaceholder')}
                  className='h-8 w-40 text-xs'
                />
                <Button size='sm' variant='outline' disabled={!supplyViewName.trim()} onClick={() => void saveSupplyView()}>
                  {t('flex.supply.views.save')}
                </Button>
                {supplyViews.length > 0 && (
                  <Button
                    size='sm'
                    variant='ghost'
                    aria-label={t('flex.supply.views.delete')}
                    disabled={!selectedSupplyView}
                    onClick={() => void deleteSupplyView(selectedSupplyView)}
                  >
                    <Trash2 className='h-3.5 w-3.5' />
                  </Button>
                )}
              </>
            )}
          </div>
          <TabsList>
            <TabsTrigger value='search'>{t('pagesC.supplyChain.tabs.search')}</TabsTrigger>
            <TabsTrigger value='inventory'>
              {t('pagesC.supplyChain.tabs.inventory', { count: docs.length })}
            </TabsTrigger>
            <TabsTrigger value='attestations'>
              {t('pagesC.supplyChain.tabs.attestations', { count: attSummary.total })}
            </TabsTrigger>
          </TabsList>

          {/* Tab 1: Cross-Service CVE & Package Search */}
          <TabsContent value='search' className='space-y-4'>
            <Card>
              <CardHeader className='pb-3'>
                <CardTitle className='text-base'>{t('pagesC.supplyChain.search.title')}</CardTitle>
                <CardDescription>{t('pagesC.supplyChain.search.description')}</CardDescription>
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
                      placeholder={t('pagesC.supplyChain.search.placeholder')}
                      className='pl-8'
                    />
                  </div>
                  <select
                    aria-label={t('pagesC.supplyChain.search.ecosystemAria')}
                    value={ecosystem}
                    onChange={(e) => setEcosystem(e.target.value)}
                    className='bg-background h-9 rounded-md border px-3 text-sm'
                  >
                    <option value=''>{t('pagesC.supplyChain.search.allEcosystems')}</option>
                    {['npm', 'pypi', 'golang', 'maven', 'apk', 'deb', 'cargo', 'oci'].map((eco) => (
                      <option key={eco} value={eco}>{eco}</option>
                    ))}
                  </select>
                  <Input
                    value={licenseFilter}
                    onChange={(e) => setLicenseFilter(e.target.value)}
                    placeholder={t('flex.supply.license')}
                    className='h-9 w-40'
                    aria-label={t('flex.supply.license')}
                  />
                  <select
                    aria-label={t('flex.supply.service')}
                    value={serviceFilter}
                    onChange={(e) => setServiceFilter(e.target.value)}
                    className='bg-background h-9 rounded-md border px-3 text-sm'
                  >
                    <option value=''>{t('flex.supply.allServices')}</option>
                    {services.map((svc) => (
                      <option key={svc.id} value={svc.id}>{svc.name}</option>
                    ))}
                  </select>
                  <div className='flex items-center gap-2'>
                    <Switch id='sbom-kev-only' checked={kevOnly} onCheckedChange={setKevOnly} />
                    <Label htmlFor='sbom-kev-only' className='text-xs'>
                      {t('pagesC.supplyChain.search.kevOnly')}
                    </Label>
                  </div>
                  <Button type='submit' size='sm' disabled={searchLoading}>
                    {searchLoading
                      ? t('pagesC.supplyChain.search.searching')
                      : t('pagesC.supplyChain.search.submit')}
                  </Button>
                </form>

                <div className='overflow-x-auto rounded-md border'>
                  <table className='w-full text-left text-sm'>
                    <thead className='bg-muted/50 text-muted-foreground text-xs uppercase'>
                      <tr>
                        <th className='px-3 py-2'>{t('pagesC.supplyChain.table.service')}</th>
                        <th className='px-3 py-2'>{t('pagesC.supplyChain.table.package')}</th>
                        <th className='px-3 py-2'>
                          {t('pagesC.supplyChain.table.ecosystemLicense')}
                        </th>
                        <th className='px-3 py-2'>{t('pagesC.supplyChain.table.artifactDigest')}</th>
                        <th className='px-3 py-2'>{t('pagesC.supplyChain.table.riskIntel')}</th>
                        <th className='px-3 py-2 text-right'>
                          {t('pagesC.supplyChain.table.findings')}
                        </th>
                      </tr>
                    </thead>
                    <tbody className='divide-y'>
                      {searchItems.length === 0 ? (
                        <tr>
                          <td colSpan={6} className='text-muted-foreground px-3 py-8 text-center text-sm'>
                            {t('pagesC.supplyChain.search.empty')}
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
                              <span className='text-muted-foreground text-xs'>{item.license_expression || t('pagesC.supplyChain.table.licenseUnknown')}</span>
                            </td>
                            <td className='px-3 py-2.5 font-mono text-xs'>
                              {item.artifact_digest ? (
                                <button type='button' onClick={() => copyValue(item.artifact_digest, t('pagesC.supplyChain.copy.digest'))} className='hover:text-foreground text-muted-foreground inline-flex items-center gap-1'>
                                  {shortDigest(item.artifact_digest)}
                                  <Copy className='h-3 w-3' />
                                </button>
                              ) : '-'}
                            </td>
                            <td className='px-3 py-2.5'>
                              <div className='flex items-center gap-1.5'>
                                {item.in_kev && <Badge variant='destructive' className='text-xs'>KEV</Badge>}
                                {item.epss_score > 0 && (
                                  <Badge variant='secondary' className='font-mono text-xs'>EPSS {(item.epss_score * 100).toFixed(1)}%</Badge>
                                )}
                                {!item.in_kev && item.epss_score === 0 && <span className='text-muted-foreground text-xs'>-</span>}
                              </div>
                            </td>
                            <td className='px-3 py-2.5 text-right'>
                              <Link href={`/dashboard/findings?service_id=${item.service_id}&status=open`} className='text-primary inline-flex items-center gap-1 text-xs hover:underline'>
                                {t('pagesC.supplyChain.table.drillDown')}{' '}
                                <ExternalLink className='h-3 w-3' />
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
                <CardTitle className='text-base'>{t('pagesC.supplyChain.inventory.title')}</CardTitle>
                <CardDescription>{t('pagesC.supplyChain.inventory.description')}</CardDescription>
              </CardHeader>
              <CardContent>
                <div className='overflow-x-auto rounded-md border'>
                  <table className='w-full text-left text-sm'>
                    <thead className='bg-muted/50 text-muted-foreground text-xs uppercase'>
                      <tr>
                        <th className='px-3 py-2'>{t('pagesC.supplyChain.table.service')}</th>
                        <th className='px-3 py-2'>{t('pagesC.supplyChain.inventory.format')}</th>
                        <th className='px-3 py-2'>{t('pagesC.supplyChain.inventory.tool')}</th>
                        <th className='px-3 py-2'>{t('pagesC.supplyChain.inventory.components')}</th>
                        <th className='px-3 py-2'>{t('pagesC.supplyChain.inventory.digest')}</th>
                        <th className='px-3 py-2'>{t('pagesC.supplyChain.inventory.ingested')}</th>
                        <th className='w-10 px-3 py-2'>
                          <span className='sr-only'>{t('flex.supply.actions')}</span>
                        </th>
                      </tr>
                    </thead>
                    <tbody className='divide-y'>
                      {docsLoading ? (
                        <tr><td colSpan={7} className='text-muted-foreground px-3 py-8 text-center'>{t('pagesC.supplyChain.inventory.loading')}</td></tr>
                      ) : docs.length === 0 ? (
                        <tr><td colSpan={7} className='text-muted-foreground px-3 py-8 text-center'>{t('pagesC.supplyChain.inventory.empty')}</td></tr>
                      ) : (
                        docs.map((doc) => (
                          <tr key={doc.id} onClick={() => void openDocDrawer(doc.id)} className='hover:bg-muted/40 cursor-pointer'>
                            <td className='px-3 py-2.5 font-medium'>{doc.service_name}</td>
                            <td className='px-3 py-2.5'>
                              <Badge variant='outline' className='uppercase'>{doc.format} {doc.spec_version}</Badge>
                            </td>
                            <td className='text-muted-foreground px-3 py-2.5 text-xs'>{doc.tool_name || '-'} {doc.tool_version}</td>
                            <td className='px-3 py-2.5 font-mono text-xs'>{doc.component_count}</td>
                            <td className='px-3 py-2.5 font-mono text-xs' onClick={(e) => e.stopPropagation()}>
                              {doc.artifact_digest ? (
                                <button type='button' onClick={() => copyValue(doc.artifact_digest, t('pagesC.supplyChain.copy.artifactDigest'))} className='hover:text-foreground text-muted-foreground inline-flex items-center gap-1'>
                                  {shortDigest(doc.artifact_digest)} <Copy className='h-3 w-3' />
                                </button>
                              ) : '-'}
                            </td>
                            <td className='text-muted-foreground px-3 py-2.5 text-xs'>
                              {doc.created_at ? doc.created_at.slice(0, 16).replace('T', ' ') : '-'}
                            </td>
                            <td className='px-3 py-2.5 text-right' onClick={(e) => e.stopPropagation()}>
                              {canDelete && (
                                <Button
                                  size='icon'
                                  variant='ghost'
                                  aria-label={t('flex.supply.archiveSbom')}
                                  onClick={() =>
                                    void archiveSupplyRecord('sbom', doc.id, doc.service_name)
                                  }
                                >
                                  <Trash2 className='h-4 w-4 text-destructive' />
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
          </TabsContent>

          {/* Tab 3: Cosign Attestations */}
          <TabsContent value='attestations' className='space-y-4'>
            <div className='grid gap-3 sm:grid-cols-3'>
              <Card><CardHeader className='pb-2'><CardDescription>{t('pagesC.supplyChain.attestations.kpi.verified')}</CardDescription><CardTitle className='text-2xl text-emerald-600 tabular-nums'>{attSummary.verified}</CardTitle></CardHeader></Card>
              <Card><CardHeader className='pb-2'><CardDescription>{t('pagesC.supplyChain.attestations.kpi.failed')}</CardDescription><CardTitle className='text-destructive text-2xl tabular-nums'>{attSummary.failed}</CardTitle></CardHeader></Card>
              <Card><CardHeader className='pb-2'><CardDescription>{t('pagesC.supplyChain.attestations.kpi.unverified')}</CardDescription><CardTitle className='text-2xl text-amber-600 tabular-nums'>{attSummary.unsigned + attSummary.unverified}</CardTitle></CardHeader></Card>
            </div>

            <Card>
              <CardHeader>
                <CardTitle className='text-base'>{t('pagesC.supplyChain.attestations.title')}</CardTitle>
                <CardDescription>{t('pagesC.supplyChain.attestations.description')}</CardDescription>
              </CardHeader>
              <CardContent className='space-y-3'>
                <div className='flex flex-wrap items-center gap-2'>
                  <select
                    aria-label={t('flex.supply.service')}
                    value={attServiceFilter}
                    onChange={(e) => setAttServiceFilter(e.target.value)}
                    className='bg-background h-9 rounded-md border px-3 text-sm'
                  >
                    <option value=''>{t('flex.supply.allServices')}</option>
                    {services.map((service) => (
                      <option key={service.id} value={service.id}>
                        {service.name}
                      </option>
                    ))}
                  </select>
                  <select
                    aria-label={t('flex.supply.verification')}
                    value={attStatusFilter}
                    onChange={(e) => setAttStatusFilter(e.target.value)}
                    className='bg-background h-9 rounded-md border px-3 text-sm'
                  >
                    <option value=''>{t('flex.supply.anyVerification')}</option>
                    <option value='verified'>{t('pagesC.supplyChain.attestations.status.verified')}</option>
                    <option value='failed'>{t('pagesC.supplyChain.attestations.status.failed')}</option>
                    <option value='unverified'>unverified</option>
                    <option value='unsigned'>unsigned</option>
                  </select>
                  <Input
                    className='h-9 w-72 font-mono text-xs'
                    placeholder={t('flex.supply.digest')}
                    value={attDigestFilter}
                    onChange={(e) => setAttDigestFilter(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') void loadAttestations();
                    }}
                  />
                  <Button size='sm' variant='outline' onClick={() => void loadAttestations()}>
                    {t('flex.supply.apply')}
                  </Button>
                  <Button size='sm' variant='ghost' onClick={resetAttestationFilters}>
                    {t('flex.supply.reset')}
                  </Button>
                  <span className='text-muted-foreground text-xs tabular-nums'>
                    {attSummary.total}
                  </span>
                </div>
                {attLoading ? (
                  <div className='text-muted-foreground py-8 text-center text-sm'>{t('pagesC.supplyChain.attestations.loading')}</div>
                ) : attestations.length === 0 ? (
                  <div className='text-muted-foreground py-8 text-center text-sm'>{t('pagesC.supplyChain.attestations.empty')}</div>
                ) : (
                  attestations.map((att) => (
                    <div key={att.id} className='flex flex-col gap-2 rounded-lg border p-4'>
                      <div className='flex flex-wrap items-center justify-between gap-2'>
                        <div className='flex items-center gap-2'>
                          <span className='font-medium'>{att.service_name}</span>
                          <span className='text-muted-foreground font-mono text-xs'>{att.image_ref}</span>
                        </div>
                        {att.verification_status === 'verified' ? (
                          <Badge className='bg-emerald-600 text-white hover:bg-emerald-600'><ShieldCheck className='mr-1 h-3 w-3' />
                            {t('pagesC.supplyChain.attestations.status.verified')}
                          </Badge>
                        ) : att.verification_status === 'failed' ? (
                          <Badge variant='destructive'><ShieldAlert className='mr-1 h-3 w-3' />
                            {t('pagesC.supplyChain.attestations.status.failed')}
                          </Badge>
                        ) : (
                          <Badge variant='outline' className='border-amber-500/50 text-amber-600'><ShieldQuestion className='mr-1 h-3 w-3' />{att.verification_status}</Badge>
                        )}
                        {canDelete && (
                          <Button
                            size='icon'
                            variant='ghost'
                            aria-label={t('flex.supply.archiveAttestation')}
                            onClick={() =>
                              void archiveSupplyRecord('attestation', att.id, att.service_name)
                            }
                          >
                            <Trash2 className='h-4 w-4 text-destructive' />
                          </Button>
                        )}
                      </div>
                      <div className='flex flex-wrap items-center gap-x-4 gap-y-1 text-xs'>
                        <button type='button' onClick={() => copyValue(att.image_digest, t('pagesC.supplyChain.copy.imageDigest'))} className='text-muted-foreground hover:text-foreground inline-flex items-center gap-1 font-mono'>
                          {att.image_digest} <Copy className='h-3 w-3' />
                        </button>
                        {att.rekor_log_index !== null && (
                          <span className='text-muted-foreground font-mono'>Rekor #{att.rekor_log_index}</span>
                        )}
                      </div>
                      <div className='text-muted-foreground grid gap-1 text-xs sm:grid-cols-2'>
                        <div>
                          <span className='font-medium'>
                            {t('pagesC.supplyChain.attestations.signer')}
                          </span>{' '}
                          {att.signer_identity || '-'}
                        </div>
                        <div>
                          <span className='font-medium'>
                            {t('pagesC.supplyChain.attestations.oidcIssuer')}
                          </span>{' '}
                          {att.oidc_issuer || '-'}
                        </div>
                      </div>
                      {att.predicate_types.length > 0 && (
                        <div className='flex flex-wrap gap-1.5 pt-1'>
                          {att.predicate_types.map((pt) => (
                            <Badge key={pt} variant='secondary' className='font-mono text-[11px]'>
                              <CheckCircle2 className='mr-1 h-3 w-3' />
                              {pt.includes('slsa')
                                ? t('pagesC.supplyChain.attestations.badgeProvenance')
                                : pt.includes('cyclonedx') || pt.includes('spdx')
                                  ? t('pagesC.supplyChain.attestations.badgeSbomAttestation')
                                  : pt}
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

        {/* Upload SBOM Modal */}
        <Dialog open={sbomOpen} onOpenChange={setSbomOpen}>
          <DialogContent className='sm:max-w-md'>
            <DialogHeader>
              <DialogTitle>{t('pagesC.supplyChain.upload.title')}</DialogTitle>
              <DialogDescription>{t('pagesC.supplyChain.upload.description')}</DialogDescription>
            </DialogHeader>
            <form onSubmit={handleUploadSbom} className='space-y-4'>
              <div className='space-y-1.5'>
                <Label htmlFor='sbom-svc'>{t('pagesC.supplyChain.form.service')}</Label>
                {services.length > 0 ? (
                  <select
                    id='sbom-svc'
                    value={sbomServiceId}
                    onChange={(e) => setSbomServiceId(e.target.value)}
                    className='bg-background h-9 w-full rounded-md border px-3 text-sm'
                  >
                    {services.map((s) => (
                      <option key={s.id} value={s.id}>{s.name}</option>
                    ))}
                  </select>
                ) : (
                  <Input
                    id='sbom-svc'
                    required
                    placeholder={t('pagesC.supplyChain.form.servicePlaceholder')}
                    value={sbomServiceId}
                    onChange={(e) => setSbomServiceId(e.target.value)}
                  />
                )}
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='sbom-digest'>{t('pagesC.supplyChain.upload.digestLabel')}</Label>
                <Input
                  id='sbom-digest'
                  placeholder='sha256:...' 
                  value={sbomDigest}
                  onChange={(e) => setSbomDigest(e.target.value)}
                  className='font-mono text-xs'
                />
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='sbom-file'>{t('pagesC.supplyChain.upload.fileLabel')}</Label>
                <Input
                  id='sbom-file'
                  type='file'
                  accept='.json,application/json'
                  required
                  onChange={(e) => setSbomFile(e.target.files?.[0] ?? null)}
                />
              </div>
              <DialogFooter>
                <Button type='button' variant='outline' onClick={() => setSbomOpen(false)}>
                  {t('common.cancel')}
                </Button>
                <Button type='submit' disabled={sbomUploading || !sbomFile}>
                  {sbomUploading
                    ? t('pagesC.supplyChain.upload.uploading')
                    : t('pagesC.supplyChain.upload.submit')}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>

        {/* Record Attestation Modal */}
        <Dialog open={attOpen} onOpenChange={setAttOpen}>
          <DialogContent className='sm:max-w-lg'>
            <DialogHeader>
              <DialogTitle>{t('pagesC.supplyChain.attestationDialog.title')}</DialogTitle>
              <DialogDescription>
                {t('pagesC.supplyChain.attestationDialog.description')}
              </DialogDescription>
            </DialogHeader>
            <form onSubmit={handleRecordAttestation} className='space-y-3.5'>
              <div className='grid gap-3 sm:grid-cols-2'>
                <div className='space-y-1.5'>
                  <Label htmlFor='att-svc'>{t('pagesC.supplyChain.form.service')}</Label>
                  {services.length > 0 ? (
                    <select
                      id='att-svc'
                      value={attServiceId}
                      onChange={(e) => setAttServiceId(e.target.value)}
                      className='bg-background h-9 w-full rounded-md border px-3 text-sm'
                    >
                      {services.map((s) => (
                        <option key={s.id} value={s.id}>{s.name}</option>
                      ))}
                    </select>
                  ) : (
                    <Input
                      id='att-svc'
                      required
                      placeholder={t('pagesC.supplyChain.form.servicePlaceholder')}
                      value={attServiceId}
                      onChange={(e) => setAttServiceId(e.target.value)}
                    />
                  )}
                </div>
                <div className='space-y-1.5'>
                  <Label htmlFor='att-status'>
                    {t('pagesC.supplyChain.attestationDialog.statusLabel')}
                  </Label>
                  <select
                    id='att-status'
                    value={attStatus}
                    onChange={(e) => setAttStatus(e.target.value as 'verified' | 'failed' | 'unverified' | 'unsigned')}
                    className='bg-background h-9 w-full rounded-md border px-3 text-sm'
                  >
                    <option value='verified'>
                      {t('pagesC.supplyChain.attestationDialog.statusVerified')}
                    </option>
                    <option value='failed'>
                      {t('pagesC.supplyChain.attestationDialog.statusFailed')}
                    </option>
                    <option value='unverified'>
                      {t('pagesC.supplyChain.attestationDialog.statusUnverified')}
                    </option>
                    <option value='unsigned'>
                      {t('pagesC.supplyChain.attestationDialog.statusUnsigned')}
                    </option>
                  </select>
                </div>
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='att-ref'>{t('pagesC.supplyChain.attestationDialog.imageRef')}</Label>
                <Input
                  id='att-ref'
                  required
                  placeholder='ghcr.io/org/payments-api:v1.0.0'
                  value={attImageRef}
                  onChange={(e) => setAttImageRef(e.target.value)}
                  className='font-mono text-xs'
                />
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='att-digest'>
                  {t('pagesC.supplyChain.attestationDialog.imageDigest')}
                </Label>
                <Input
                  id='att-digest'
                  required
                  placeholder={t('pagesC.supplyChain.attestationDialog.digestPlaceholder')}
                  value={attImageDigest}
                  onChange={(e) => setAttImageDigest(e.target.value)}
                  className='font-mono text-xs'
                />
              </div>
              <div className='grid gap-3 sm:grid-cols-2'>
                <div className='space-y-1.5'>
                  <Label htmlFor='att-signer'>
                    {t('pagesC.supplyChain.attestationDialog.signerIdentity')}
                  </Label>
                  <Input
                    id='att-signer'
                    placeholder='https://github.com/org/repo/.github/workflows/...' 
                    value={attSigner}
                    onChange={(e) => setAttSigner(e.target.value)}
                    className='text-xs'
                  />
                </div>
                <div className='space-y-1.5'>
                  <Label htmlFor='att-rekor'>
                    {t('pagesC.supplyChain.attestationDialog.rekorIndex')}
                  </Label>
                  <Input
                    id='att-rekor'
                    type='number'
                    min='0'
                    placeholder='14820411'
                    value={attRekorIdx}
                    onChange={(e) => setAttRekorIdx(e.target.value)}
                    className='font-mono text-xs'
                  />
                </div>
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='att-issuer'>
                  {t('pagesC.supplyChain.attestationDialog.oidcIssuer')}
                </Label>
                <Input
                  id='att-issuer'
                  value={attIssuer}
                  onChange={(e) => setAttIssuer(e.target.value)}
                  className='font-mono text-xs'
                />
              </div>
              <DialogFooter>
                <Button type='button' variant='outline' onClick={() => setAttOpen(false)}>
                  {t('common.cancel')}
                </Button>
                <Button type='submit' disabled={attSaving}>
                  {attSaving
                    ? t('pagesC.supplyChain.attestationDialog.recording')
                    : t('pagesC.supplyChain.actions.recordAttestation')}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>

        <Sheet open={drawerOpen} onOpenChange={setDrawerOpen}>
          <SheetContent className='w-full overflow-y-auto sm:max-w-xl'>
            <SheetHeader>
              <SheetTitle className='flex items-center gap-2'>
                <Package className='h-4 w-4' />
                {selectedDoc
                  ? `${selectedDoc.service_name} (${selectedDoc.format.toUpperCase()} ${selectedDoc.spec_version})`
                  : t('pagesC.supplyChain.sheet.loading')}
              </SheetTitle>
              <SheetDescription>
                {selectedDoc
                  ? t('pagesC.supplyChain.sheet.summary', {
                      count: selectedDoc.component_count,
                      digest: shortDigest(selectedDoc.artifact_digest)
                    })
                  : t('pagesC.supplyChain.sheet.fetching')}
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
