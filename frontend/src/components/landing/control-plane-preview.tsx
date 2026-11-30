'use client';

import { useMemo, useState } from 'react';
import {
  IconAlertTriangle,
  IconCheck,
  IconCpu,
  IconKey,
  IconPackage,
  IconShieldCheck,
  IconAdjustmentsHorizontal,
  IconShieldX
} from '@tabler/icons-react';
import { CountUp } from './crayon-typography';
import { GlassSurface } from './glass-primitives';
import { useI18n } from '@/components/i18n/locale-provider';
import type { Translator } from '@/lib/i18n/config';
import { cn } from '@/lib/utils';

type PresetId = 'zero-day' | 'clean' | 'unsigned';
type ViewTab = 'gate' | 'sbom' | 'mcp';

interface FindingRecord {
  id: string;
  target: string;
  cvss: number;
  epss: number;
  kev: boolean;
  exposure: number;
  statusNote: string;
}

interface ScenarioState {
  label: string;
  shortLabel: string;
  commit: string;
  digest: string;
  cosignVerified: boolean;
  cosignNote: string;
  secretsCount: number;
  secretNote: string;
  findings: FindingRecord[];
}

function buildScenarios(t: Translator): Record<PresetId, ScenarioState> {
  return {
    'zero-day': {
      label: t('landingExtras.sandbox.preset.zeroDay.label'),
      shortLabel: t('landingExtras.sandbox.preset.zeroDay.short'),
      commit: 'payments-api @ 8f3a1c2',
      digest: 'sha256:9f86d081884c7d65...e4b2',
      cosignVerified: true,
      cosignNote: 'Sigstore Rekor #14820411 (Fulcio OIDC)',
      secretsCount: 0,
      secretNote: t('landingExtras.sandbox.secrets.none'),
      findings: [
        {
          id: 'CVE-2020-8203',
          target: 'lodash@4.17.20',
          cvss: 7.4,
          epss: 0.84,
          kev: true,
          exposure: 9.2,
          statusNote: t('landingExtras.sandbox.finding.note.kevActive')
        },
        {
          id: 'CVE-2024-3094',
          target: 'image layer (xz-utils)',
          cvss: 8.1,
          epss: 0.42,
          kev: false,
          exposure: 6.5,
          statusNote: t('landingExtras.sandbox.finding.note.backdoor')
        }
      ]
    },
    clean: {
      label: t('landingExtras.sandbox.preset.clean.label'),
      shortLabel: t('landingExtras.sandbox.preset.clean.short'),
      commit: 'payments-api @ 4c9e2b7',
      digest: 'sha256:4a91f7b2c019a8d3...c801',
      cosignVerified: true,
      cosignNote: 'Sigstore Rekor #14820994 (Fulcio OIDC)',
      secretsCount: 0,
      secretNote: t('landingExtras.sandbox.secrets.none'),
      findings: [
        {
          id: 'CVE-2020-8203',
          target: 'lodash@4.17.21 (patched)',
          cvss: 2.1,
          epss: 0.02,
          kev: false,
          exposure: 2.0,
          statusNote: t('landingExtras.sandbox.finding.note.upgraded')
        },
        {
          id: 'CVE-2024-3094',
          target: 'image layer (hardened)',
          cvss: 3.1,
          epss: 0.08,
          kev: false,
          exposure: 2.5,
          statusNote: t('landingExtras.sandbox.finding.note.rebuilt')
        }
      ]
    },
    unsigned: {
      label: t('landingExtras.sandbox.preset.unsigned.label'),
      shortLabel: t('landingExtras.sandbox.preset.unsigned.short'),
      commit: 'checkout-svc @ d17b04a',
      digest: 'unpinned (:latest mutable tag)',
      cosignVerified: false,
      cosignNote: t('landingExtras.sandbox.cosign.note.unsigned'),
      secretsCount: 1,
      secretNote: t('landingExtras.sandbox.secrets.live'),
      findings: [
        {
          id: 'CVE-2020-8203',
          target: 'lodash@4.17.21 (patched)',
          cvss: 2.1,
          epss: 0.04,
          kev: false,
          exposure: 2.0,
          statusNote: t('landingExtras.sandbox.finding.note.lockfile')
        },
        {
          id: 'CVE-2024-3094',
          target: 'image layer (alpine-3.19)',
          cvss: 8.1,
          epss: 0.42,
          kev: false,
          exposure: 7.0,
          statusNote: t('landingExtras.sandbox.finding.note.baseLayerEpss')
        }
      ]
    }
  };
}

function computeRbvmScore(f: FindingRecord, epssThreshold: number): number {
  // Weighted RBVM formula: CVSS 35% + EPSS 30% + KEV 25% + Exposure 10%
  // Scaled to 0-100 with slight sensitivity when EPSS breaches policy threshold.
  const cvssPart = (f.cvss / 10) * 35;
  const epssPart = f.epss * 30;
  const kevPart = f.kev ? 25 : 0;
  const exposurePart = (f.exposure / 10) * 10;
  const breachBoost = f.epss >= epssThreshold ? 6 : 0;
  return Math.min(100, Math.round(cvssPart + epssPart + kevPart + exposurePart + breachBoost));
}

export function ControlPlanePreview() {
  const { t } = useI18n();
  const [preset, setPreset] = useState<PresetId>('zero-day');
  const [epssThreshold, setEpssThreshold] = useState<number>(0.7);
  const [blockKev, setBlockKev] = useState<boolean>(true);
  const [requireCosign, setRequireCosign] = useState<boolean>(true);
  const [blockSecrets, setBlockSecrets] = useState<boolean>(true);
  const [activeTab, setActiveTab] = useState<ViewTab>('gate');

  const scenarios = useMemo(() => buildScenarios(t), [t]);
  const scenario = scenarios[preset];

  const evaluation = useMemo(() => {
    const evaluatedFindings = scenario.findings.map((f) => {
      const rbvm = computeRbvmScore(f, epssThreshold);
      const breachesEpss = f.epss >= epssThreshold;
      const breachesKev = blockKev && f.kev;
      const blocked = breachesEpss || breachesKev;
      const reasons: string[] = [];
      if (breachesKev) reasons.push('CISA KEV');
      if (breachesEpss) reasons.push(`EPSS >= ${epssThreshold.toFixed(2)}`);
      return { ...f, rbvm, blocked, reasons };
    });

    const cosignBlocked = requireCosign && !scenario.cosignVerified;
    const secretsBlocked = blockSecrets && scenario.secretsCount > 0;

    const blockingReasons: string[] = [];
    evaluatedFindings.forEach((f) => {
      if (f.blocked) blockingReasons.push(`${f.id} (${f.reasons.join(' + ')})`);
    });
    if (cosignBlocked) blockingReasons.push(t('landingExtras.sandbox.reason.cosign'));
    if (secretsBlocked) blockingReasons.push(t('landingExtras.sandbox.reason.secret'));

    const isFail = blockingReasons.length > 0;
    const maxRbvm = Math.max(...evaluatedFindings.map((f) => f.rbvm));

    return {
      evaluatedFindings,
      cosignBlocked,
      secretsBlocked,
      blockingReasons,
      isFail,
      maxRbvm
    };
  }, [blockKev, blockSecrets, epssThreshold, requireCosign, scenario, t]);

  return (
    <div className='space-y-6'>
      {/* Interactive Policy Gate Sandbox */}
      <div className='grid gap-5 lg:grid-cols-12'>
        {/* Left Panel: Tactile Policy Controls (5 cols) */}
        <GlassSurface
          borderRadius={22}
          intensity={6}
          className='flex flex-col justify-between p-5 sm:p-6 lg:col-span-5'
        >
          <div className='space-y-5'>
            <div className='flex items-center justify-between gap-2 border-b border-white/[0.07] pb-3.5'>
              <div className='flex items-center gap-2 font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-[0.16em] text-amber-200/90 uppercase'>
                <IconAdjustmentsHorizontal className='h-3.5 w-3.5 text-amber-300' />
                {t('landingExtras.sandbox.controls.title')}
              </div>
              <span className='font-[family-name:var(--font-jetbrains-mono)] text-[10px] text-zinc-400'>
                {t('landingExtras.sandbox.controls.eval')}
              </span>
            </div>

            {/* 3 Quick Presets */}
            <div>
              <div className='mb-2 font-[family-name:var(--font-jetbrains-mono)] text-[10px] tracking-[0.16em] text-zinc-400 uppercase'>
                {t('landingExtras.sandbox.preset.label')}
              </div>
              <div className='grid grid-cols-1 gap-2 sm:grid-cols-3 lg:grid-cols-1'>
                {(['zero-day', 'clean', 'unsigned'] as PresetId[]).map((id) => {
                  const active = preset === id;
                  return (
                    <button
                      key={id}
                      type='button'
                      onClick={() => setPreset(id)}
                      aria-pressed={active}
                      className={cn(
                        'flex min-h-[44px] cursor-pointer items-center justify-between rounded-xl border px-3.5 py-2 text-left text-xs font-medium transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80',
                        active
                          ? 'border-amber-300/45 bg-amber-300/[0.12] text-amber-100'
                          : 'border-white/[0.08] bg-white/[0.02] text-zinc-300 hover:border-white/[0.18] hover:text-zinc-100'
                      )}
                    >
                      <span>{scenarios[id].label}</span>
                      <span className='font-[family-name:var(--font-jetbrains-mono)] text-[10px] opacity-75'>
                        {active
                          ? t('landingExtras.sandbox.preset.active')
                          : t('landingExtras.sandbox.preset.load')}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* EPSS Threshold Slider */}
            <div className='rounded-xl border border-white/[0.07] bg-black/35 p-4'>
              <div className='flex items-center justify-between gap-2'>
                <label
                  htmlFor='epss-threshold-slider'
                  className='text-xs font-medium text-zinc-200'
                >
                  {t('landingExtras.sandbox.threshold.label')}
                </label>
                <span className='rounded-[4px] border border-amber-300/30 bg-amber-300/10 px-2 py-0.5 font-[family-name:var(--font-jetbrains-mono)] text-xs font-semibold text-amber-200 tabular-nums'>
                  {epssThreshold.toFixed(2)}
                </span>
              </div>
              <input
                id='epss-threshold-slider'
                type='range'
                min={0.1}
                max={0.95}
                step={0.05}
                value={epssThreshold}
                onChange={(e) => setEpssThreshold(parseFloat(e.target.value))}
                className='mt-3 h-2 w-full min-h-[28px] cursor-pointer appearance-none rounded-lg bg-white/10 accent-amber-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
              />
              <div className='mt-1 flex justify-between font-[family-name:var(--font-jetbrains-mono)] text-[10px] text-zinc-400 tabular-nums'>
                <span>{t('landingExtras.sandbox.threshold.min')}</span>
                <span>{t('landingExtras.sandbox.threshold.mid')}</span>
                <span>{t('landingExtras.sandbox.threshold.max')}</span>
              </div>
            </div>

            {/* 3 Tactile Policy Toggles */}
            <div className='space-y-2'>
              {[
                {
                  id: 'toggle-kev',
                  label: t('landingExtras.sandbox.toggle.kev.label'),
                  sub: t('landingExtras.sandbox.toggle.kev.hint'),
                  checked: blockKev,
                  onToggle: () => setBlockKev((v) => !v)
                },
                {
                  id: 'toggle-cosign',
                  label: t('landingExtras.sandbox.toggle.cosign.label'),
                  sub: t('landingExtras.sandbox.toggle.cosign.hint'),
                  checked: requireCosign,
                  onToggle: () => setRequireCosign((v) => !v)
                },
                {
                  id: 'toggle-secrets',
                  label: t('landingExtras.sandbox.toggle.secrets.label'),
                  sub: t('landingExtras.sandbox.toggle.secrets.hint'),
                  checked: blockSecrets,
                  onToggle: () => setBlockSecrets((v) => !v)
                }
              ].map((item) => (
                <button
                  key={item.id}
                  type='button'
                  role='switch'
                  aria-label={item.label}
                  aria-checked={item.checked}
                  onClick={item.onToggle}
                  className='flex min-h-[48px] w-full cursor-pointer items-center justify-between gap-3 rounded-xl border border-white/[0.07] bg-white/[0.02] px-3.5 py-2.5 text-left transition-colors hover:border-white/[0.16] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                >
                  <div>
                    <div className='text-xs font-medium text-zinc-100'>{item.label}</div>
                    <div className='text-[11px] text-zinc-400'>{item.sub}</div>
                  </div>
                  <span
                    aria-hidden='true'
                    className={cn(
                      'relative inline-flex h-6 w-11 shrink-0 items-center rounded-full border transition-colors',
                      item.checked
                        ? 'border-amber-300/50 bg-amber-300/25'
                        : 'border-white/15 bg-white/[0.06]'
                    )}
                  >
                    <span
                      className={cn(
                        'inline-block h-4 w-4 rounded-full transition-transform',
                        item.checked
                          ? 'translate-x-5 bg-amber-200'
                          : 'translate-x-1 bg-zinc-400'
                      )}
                    />
                  </span>
                </button>
              ))}
            </div>
          </div>
        </GlassSurface>

        {/* Right Panel: Dynamic Semantic Glass Evaluation (7 cols) */}
        <GlassSurface
          borderRadius={22}
          intensity={9}
          tone={evaluation.isFail ? 'rose' : 'emerald'}
          className='flex flex-col justify-between p-5 sm:p-6 lg:col-span-7'
        >
          <div>
            {/* Header Verdict + Secondary Sandbox Tabs */}
            <div className='flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.08] pb-4'>
              <div>
                <div className='font-[family-name:var(--font-jetbrains-mono)] text-[10px] tracking-[0.16em] text-zinc-400 uppercase'>
                  {t('landingExtras.sandbox.verdict.live')} {'\u00B7'} {scenario.commit}
                </div>
                <div
                  aria-live='polite'
                  className={cn(
                    'mt-1.5 inline-flex items-center gap-2 font-[family-name:var(--font-jetbrains-mono)] text-sm font-semibold tracking-wider uppercase sm:text-base',
                    evaluation.isFail ? 'text-rose-300' : 'text-emerald-300'
                  )}
                >
                  {evaluation.isFail ? (
                    <IconShieldX className='h-5 w-5 text-rose-400' />
                  ) : (
                    <IconShieldCheck className='h-5 w-5 text-emerald-400' />
                  )}
                  <span>
                    {evaluation.isFail
                      ? t('landingExtras.sandbox.verdict.fail')
                      : t('landingExtras.sandbox.verdict.pass')}
                  </span>
                </div>
              </div>

              {/* Secondary Tabs inside Sandbox */}
              <div
                role='tablist'
                aria-label={t('landingExtras.sandbox.tabs.aria')}
                className='flex flex-wrap gap-1 rounded-xl border border-white/[0.08] bg-black/45 p-1'
              >
                {[
                  { id: 'gate' as const, label: t('landingExtras.sandbox.tabs.gate') },
                  { id: 'sbom' as const, label: t('landingExtras.sandbox.tabs.sbom') },
                  { id: 'mcp' as const, label: t('landingExtras.sandbox.tabs.mcp') }
                ].map((tab) => (
                  <button
                    key={tab.id}
                    role='tab'
                    type='button'
                    aria-selected={activeTab === tab.id}
                    onClick={() => setActiveTab(tab.id)}
                    className={cn(
                      'min-h-[38px] cursor-pointer rounded-lg px-3 py-1.5 font-[family-name:var(--font-jetbrains-mono)] text-[11px] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80',
                      activeTab === tab.id
                        ? 'bg-white/[0.12] font-medium text-zinc-50'
                        : 'text-zinc-400 hover:text-zinc-200'
                    )}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Tab 1: Live Policy Gate Findings */}
            {activeTab === 'gate' && (
              <div className='mt-5 space-y-3'>
                {evaluation.evaluatedFindings.map((f) => (
                  <div
                    key={f.id}
                    className={cn(
                      'flex flex-col justify-between gap-3 rounded-xl border p-4 transition-colors sm:flex-row sm:items-center',
                      f.blocked
                        ? 'border-rose-500/35 bg-rose-500/[0.06]'
                        : 'border-white/[0.08] bg-black/35'
                    )}
                  >
                    <div className='min-w-0'>
                      <div className='flex flex-wrap items-center gap-2 font-[family-name:var(--font-jetbrains-mono)] text-xs'>
                        <span className='font-semibold text-zinc-100'>{f.id}</span>
                        <span className='text-zinc-500'>{'\u00B7'}</span>
                        <span className='text-zinc-300'>{f.target}</span>
                        <span className='text-zinc-500'>{'\u00B7'}</span>
                        <span className='text-amber-200 tabular-nums'>
                          EPSS {f.epss.toFixed(2)}
                        </span>
                        {f.kev && (
                          <span className='rounded-[3px] border border-rose-500/40 bg-rose-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-rose-200'>
                            KEV
                          </span>
                        )}
                      </div>
                      <div className='mt-1 text-xs text-zinc-400'>{f.statusNote}</div>
                    </div>
                    <div className='flex shrink-0 items-center gap-3'>
                      <div className='text-right'>
                        <div className='font-[family-name:var(--font-jetbrains-mono)] text-[10px] text-zinc-400 uppercase'>
                          {t('landingExtras.sandbox.finding.rbvm')}
                        </div>
                        <div
                          className={cn(
                            'font-[family-name:var(--font-jetbrains-mono)] text-base font-semibold tabular-nums',
                            f.blocked ? 'text-rose-300' : 'text-zinc-100'
                          )}
                        >
                          {f.rbvm}/100
                        </div>
                      </div>
                      <span
                        className={cn(
                          'rounded-[4px] border px-2 py-1 font-[family-name:var(--font-jetbrains-mono)] text-[10px] font-semibold uppercase',
                          f.blocked
                            ? 'border-rose-500/40 bg-rose-500/15 text-rose-200'
                            : 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                        )}
                      >
                        {f.blocked
                          ? t('landingExtras.sandbox.finding.block')
                          : t('landingExtras.sandbox.finding.allow')}
                      </span>
                    </div>
                  </div>
                ))}

                {/* 3rd Item: Cosign Sigstore Bundle & Secrets Check */}
                <div
                  className={cn(
                    'flex flex-col justify-between gap-3 rounded-xl border p-4 transition-colors sm:flex-row sm:items-center',
                    evaluation.cosignBlocked || evaluation.secretsBlocked
                      ? 'border-rose-500/35 bg-rose-500/[0.06]'
                      : 'border-white/[0.08] bg-black/35'
                  )}
                >
                  <div className='min-w-0'>
                    <div className='flex flex-wrap items-center gap-2 font-[family-name:var(--font-jetbrains-mono)] text-xs'>
                      <span className='font-semibold text-zinc-100'>
                        {t('landingExtras.sandbox.cosign.title')}
                      </span>
                      <span className='text-zinc-500'>{'\u00B7'}</span>
                      <span className='truncate text-zinc-300'>{scenario.digest}</span>
                    </div>
                    <div className='mt-1 flex flex-wrap items-center gap-3 text-xs text-zinc-400'>
                      <span>{scenario.cosignNote}</span>
                      <span className='text-zinc-600'>{'\u00B7'}</span>
                      <span className='inline-flex items-center gap-1'>
                        <IconKey className='h-3 w-3 text-amber-200/80' />
                        {scenario.secretNote}
                      </span>
                    </div>
                  </div>
                  <span
                    className={cn(
                      'shrink-0 rounded-[4px] border px-2 py-1 font-[family-name:var(--font-jetbrains-mono)] text-[10px] font-semibold uppercase',
                      evaluation.cosignBlocked || evaluation.secretsBlocked
                        ? 'border-rose-500/40 bg-rose-500/15 text-rose-200'
                        : 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                    )}
                  >
                    {evaluation.cosignBlocked || evaluation.secretsBlocked
                      ? t('landingExtras.sandbox.finding.block')
                      : t('landingExtras.sandbox.cosign.verified')}
                  </span>
                </div>
              </div>
            )}

            {/* Tab 2: SBOM & Cosign Digest */}
            {activeTab === 'sbom' && (
              <div className='mt-5 space-y-3 font-[family-name:var(--font-jetbrains-mono)] text-xs'>
                <div className='rounded-xl border border-white/[0.08] bg-black/45 p-4'>
                  <div className='flex items-center gap-2 text-amber-200/90'>
                    <IconPackage className='h-4 w-4' />
                    {t('landingExtras.sandbox.sbom.graph')}
                  </div>
                  <div className='mt-3 space-y-2 text-zinc-300'>
                    <div className='flex justify-between gap-2 border-b border-white/[0.06] pb-1.5'>
                      <span className='text-zinc-400'>
                        {t('landingExtras.sandbox.sbom.pinnedDigest')}
                      </span>
                      <span className='truncate text-zinc-100'>{scenario.digest}</span>
                    </div>
                    <div className='flex justify-between gap-2 border-b border-white/[0.06] pb-1.5'>
                      <span className='text-zinc-400'>
                        {t('landingExtras.sandbox.sbom.sigstore')}
                      </span>
                      <span
                        className={
                          scenario.cosignVerified ? 'text-emerald-300' : 'text-rose-300'
                        }
                      >
                        {scenario.cosignVerified
                          ? t('landingExtras.sandbox.cosign.verified')
                          : t('landingExtras.sandbox.cosign.missing')}
                      </span>
                    </div>
                    <div className='flex justify-between gap-2 border-b border-white/[0.06] pb-1.5'>
                      <span className='text-zinc-400'>
                        {t('landingExtras.sandbox.sbom.packages')}
                      </span>
                      <span className='tabular-nums text-zinc-100'>
                        {t('landingExtras.sandbox.sbom.purls')}
                      </span>
                    </div>
                    <div className='flex justify-between gap-2'>
                      <span className='text-zinc-400'>
                        {t('landingExtras.sandbox.sbom.blastRadius')}
                      </span>
                      <span className='text-amber-200'>
                        {scenario.findings[0].target}
                      </span>
                    </div>
                  </div>
                </div>
                <div className='rounded-xl border border-white/[0.07] bg-white/[0.02] p-3.5 text-[11px] leading-relaxed text-zinc-300'>
                  {t('landingExtras.sandbox.sbom.help')}
                </div>
              </div>
            )}

            {/* Tab 3: MCP Agent Tool Call */}
            {activeTab === 'mcp' && (
              <div className='mt-5 space-y-3'>
                <div className='rounded-xl border border-white/[0.08] bg-black/55 p-4 font-[family-name:var(--font-jetbrains-mono)] text-xs'>
                  <div className='mb-2 flex items-center justify-between text-[10px] text-amber-200/90 uppercase'>
                    <span className='inline-flex items-center gap-1.5'>
                      <IconCpu className='h-3.5 w-3.5' />
                      {t('landingExtras.sandbox.mcp.title')}
                    </span>
                    <span className='text-zinc-400'>scope: policy:read</span>
                  </div>
                  <pre className='overflow-x-auto text-[11px] leading-relaxed text-zinc-200'>
{`{
  "tool": "evaluate_policy_gate",
  "arguments": {
    "service": "payments-api",
    "epss_threshold": ${epssThreshold.toFixed(2)},
    "block_cisa_kev": ${blockKev},
    "require_cosign": ${requireCosign}
  },
  "result": {
    "verdict": "${evaluation.isFail ? 'FAIL' : 'PASS'}",
    "exit_code": ${evaluation.isFail ? 1 : 0},
    "max_rbvm_score": ${evaluation.maxRbvm},
    "audit_recorded": true
  }
}`}
                  </pre>
                </div>
                <div className='flex items-center gap-2 text-xs text-zinc-400'>
                  <IconCheck className='h-3.5 w-3.5 shrink-0 text-emerald-400' />
                  <span>{t('landingExtras.sandbox.mcp.note')}</span>
                </div>
              </div>
            )}
          </div>

          {/* Footer Summary Strip */}
          <div className='mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.08] pt-4 text-xs'>
            <div className='flex items-center gap-2 text-zinc-300'>
              {evaluation.isFail ? (
                <IconAlertTriangle className='h-4 w-4 shrink-0 text-rose-400' />
              ) : (
                <IconCheck className='h-4 w-4 shrink-0 text-emerald-400' />
              )}
              <span>
                {evaluation.isFail
                  ? t('landingExtras.sandbox.summary.fail', {
                      count: evaluation.blockingReasons.length
                    })
                  : t('landingExtras.sandbox.summary.pass')}
              </span>
            </div>
            <div className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-zinc-400 tabular-nums'>
              {t('landingExtras.sandbox.summary.peak')}{' '}
              <span className='text-zinc-100'>{evaluation.maxRbvm}/100</span>
            </div>
          </div>
        </GlassSurface>
      </div>

      {/* 4 B2B Posture Metrics */}
      <div className='grid grid-cols-2 gap-3.5 lg:grid-cols-4'>
        {[
          {
            value: 4,
            suffix: '',
            label: t('landingExtras.sandbox.metric.rbac.label'),
            sub: t('landingExtras.sandbox.metric.rbac.sub')
          },
          {
            textValue: 'ASVS v5.0',
            label: t('landingExtras.sandbox.metric.asvs.label'),
            sub: t('landingExtras.sandbox.metric.asvs.sub')
          },
          {
            textValue: 'HMAC-256',
            label: t('landingExtras.sandbox.metric.hmac.label'),
            sub: t('landingExtras.sandbox.metric.hmac.sub')
          },
          {
            value: 0,
            suffix: '',
            label: t('landingExtras.sandbox.metric.writes.label'),
            sub: t('landingExtras.sandbox.metric.writes.sub')
          }
        ].map((m) => (
          <GlassSurface
            key={m.label}
            borderRadius={16}
            intensity={5}
            className='p-4 sm:p-5'
          >
            <div className='font-[family-name:var(--font-outfit)] text-2xl font-semibold tracking-[-0.02em] text-zinc-50 tabular-nums sm:text-3xl'>
              {m.textValue ? (
                m.textValue
              ) : (
                <CountUp to={m.value ?? 0} suffix={m.suffix ?? ''} />
              )}
            </div>
            <div className='mt-1.5 text-xs font-medium text-zinc-200'>{m.label}</div>
            <div className='mt-0.5 text-[11px] text-zinc-400'>{m.sub}</div>
          </GlassSurface>
        ))}
      </div>
    </div>
  );
}
