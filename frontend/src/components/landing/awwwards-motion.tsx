'use client';

import React, { useRef, useState, useSyncExternalStore } from 'react';
import {
  motion,
  type MotionValue,
  useReducedMotion,
  useScroll,
  useTransform
} from 'motion/react';
import {
  IconFileDescription,
  IconFlame,
  IconShieldCheck,
  IconTerminal2
} from '@tabler/icons-react';
import { GlassSurface } from './glass-primitives';
import { cn } from '@/lib/utils';

const emptySubscribe = () => () => {};
function useIsHydrated() {
  return useSyncExternalStore(emptySubscribe, () => true, () => false);
}

/**
 * 2. TextRollup (adapted from unizoy-ui/ui/text-rollup-effect.tsx).
 * Crisp 3D vertical hover text roll for navigation items and CTAs.
 */
export function TextRollup({
  children,
  className
}: {
  children: string;
  className?: string;
}) {
  return (
    <span className={cn('group/roll relative inline-block overflow-hidden align-bottom leading-tight', className)}>
      <span className='block transition-transform duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover/roll:-translate-y-full'>
        {children}
      </span>
      <span
        aria-hidden='true'
        className='absolute inset-0 block translate-y-full text-amber-200 transition-transform duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover/roll:translate-y-0'
      >
        {children}
      </span>
    </span>
  );
}

/**
 * 3. SplitFlapBadge (adapted from react-bits/TextAnimations/SplitFlapText).
 * Mechanical departure-board flip accent for live Policy Gate / Cosign verdicts.
 */
export function SplitFlapBadge({
  text,
  tone = 'emerald',
  className
}: {
  text: string;
  tone?: 'emerald' | 'rose';
  className?: string;
}) {
  const reduced = useReducedMotion();
  const [flipCount, setFlipCount] = useState(0);

  return (
    <span
      onMouseEnter={() => {
        if (!reduced) setFlipCount((c) => c + 1);
      }}
      className={cn(
        'inline-flex items-center overflow-hidden rounded-[3px] border px-1.5 py-0.5 font-[family-name:var(--font-jetbrains-mono)] text-[10px] font-medium tracking-wider uppercase',
        tone === 'rose'
          ? 'border-rose-500/25 bg-rose-500/[0.08] text-rose-300'
          : 'border-emerald-500/25 bg-emerald-500/[0.07] text-emerald-300',
        className
      )}
    >
      <motion.span
        key={flipCount}
        initial={flipCount === 0 ? false : { rotateX: -75, opacity: 0.4 }}
        animate={{ rotateX: 0, opacity: 1 }}
        transition={{ duration: 0.32, ease: [0.22, 1, 0.36, 1] }}
        style={{ transformOrigin: 'center bottom' }}
        className='inline-block'
      >
        {text}
      </motion.span>
    </span>
  );
}

/**
 * 4. PerspectiveHeroWrap (adapted from olivierlarose-repos/perspective-section-transition).
 * Gently scales & tilts Hero into depth as the next section glides upward.
 */
export function PerspectiveHeroWrap({
  children,
  className
}: {
  children: React.ReactNode;
  className?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const reduced = useReducedMotion();
  const hydrated = useIsHydrated();
  const { scrollYProgress } = useScroll({
    target: ref,
    offset: ['start start', 'end start']
  });
  const scale = useTransform(scrollYProgress, [0, 1], [1, 0.94]);
  const opacity = useTransform(scrollYProgress, [0, 0.85, 1], [1, 0.92, 0.65]);

  return (
    <div ref={ref} className={cn('relative', className)}>
      <motion.div
        style={hydrated && !reduced ? { scale, opacity, transformOrigin: 'center top' } : undefined}
      >
        {children}
      </motion.div>
    </div>
  );
}

/**
 * 5. ScrollRevealManifesto (olivierlarose text-gradient-opacity-on-scroll + codrops .hx-13 selection bracket).
 */
const MANIFESTO_TOKENS: { word: string; style?: 'bracket' | 'stabilo' }[] = [
  { word: 'Security' },
  { word: 'teams' },
  { word: 'drown' },
  { word: 'in' },
  { word: 'flat' },
  { word: 'CVSS' },
  { word: 'alerts.' },
  { word: 'DevSecOps' },
  { word: 'Hub' },
  { word: 'correlates' },
  { word: 'SARIF 2.1.0,', style: 'bracket' },
  { word: 'FIRST EPSS,', style: 'bracket' },
  { word: 'CISA KEV,', style: 'stabilo' },
  { word: 'and' },
  { word: 'immutable' },
  { word: 'Cosign digests', style: 'bracket' },
  { word: 'so' },
  { word: 'only' },
  { word: 'real exploit paths', style: 'stabilo' },
  { word: 'block' },
  { word: 'production.' }
];

function ManifestoWord({
  token,
  index,
  total,
  progress,
  disabled
}: {
  token: { word: string; style?: 'bracket' | 'stabilo' };
  index: number;
  total: number;
  progress: MotionValue<number>;
  disabled: boolean;
}) {
  const start = (index / total) * 0.72;
  const end = Math.min(1, start + 0.16);
  const opacity = useTransform(progress, [start, end], [0.22, 1]);

  return (
    <motion.span
      style={disabled ? undefined : { opacity }}
      className={cn(
        'relative mr-[0.28em] inline-block',
        token.style === 'bracket' &&
          'rounded border border-emerald-400/35 bg-emerald-500/[0.12] px-2 py-0.5 font-mono text-[0.82em] text-emerald-200',
        token.style === 'stabilo' &&
          'rounded-[6px] bg-gradient-to-r from-amber-300/95 to-amber-400/90 px-2 py-0.5 font-semibold text-[#07090D] -skew-x-6'
      )}
    >
      {token.style === 'bracket' && (
        <>
          <span aria-hidden='true' className='pointer-events-none absolute -top-0.5 -left-0.5 h-2 w-2 border-t-2 border-l-2 border-emerald-300' />
          <span aria-hidden='true' className='pointer-events-none absolute -right-0.5 -bottom-0.5 h-2 w-2 border-r-2 border-b-2 border-emerald-300' />
        </>
      )}
      <span className={token.style === 'stabilo' ? 'inline-block skew-x-6' : undefined}>
        {token.word}
      </span>
    </motion.span>
  );
}

export function ScrollRevealManifesto() {
  const ref = useRef<HTMLDivElement>(null);
  const reduced = useReducedMotion();
  const hydrated = useIsHydrated();
  const { scrollYProgress } = useScroll({
    target: ref,
    offset: ['start 0.85', 'end 0.45']
  });
  const disabled = !hydrated || Boolean(reduced);

  return (
    <section ref={ref} className='relative border-b border-white/[0.06] bg-[#07090D] py-24 lg:py-32'>
      <div className='mx-auto max-w-5xl px-4'>
        <div className='mb-5 font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-[0.22em] text-zinc-400 uppercase'>
          <span className='text-amber-200/80'>00</span> {'\u2014'} WHY RISK-BASED CONTROL PLANE
        </div>
        <p className='text-2xl leading-[1.45] font-medium tracking-tight text-zinc-100 sm:text-4xl sm:leading-[1.42]'>
          {MANIFESTO_TOKENS.map((tok, idx) => (
            <ManifestoWord
              key={`${tok.word}-${idx}`}
              token={tok}
              index={idx}
              total={MANIFESTO_TOKENS.length}
              progress={scrollYProgress}
              disabled={disabled}
            />
          ))}
        </p>
      </div>
    </section>
  );
}

/**
 * 6. StickyPipelineStack (olivierlarose cards-parallax + codrops StickySections).
 * 4 Liquid Glass pipeline stage cards that stack with smooth depth scaling on scroll.
 */
const PIPELINE_STAGES = [
  {
    step: '01',
    tag: 'SARIF 2.1.0 + HMAC',
    title: 'Signed CI Ingestion with 4-Tuple Idempotency',
    body: 'GitHub Actions and Jenkins push Semgrep & Trivy SARIF payloads signed with HMAC-SHA256 and 5-minute anti-replay timestamps. Duplicate CI retries never inflate finding counts.',
    meta: 'POST /api/v1/ingest/sarif  \u00B7  Private gzip archive',
    accent: 'emerald' as const,
    icon: IconTerminal2
  },
  {
    step: '02',
    tag: 'FIRST EPSS + CISA KEV',
    title: 'Composite RBVM Prioritization & Honest MTTR',
    body: 'Every finding is enriched against threat-intel feeds and weighted by service exposure. Persistent first-seen timestamps keep MTTR accurate across rescans.',
    meta: 'CVSS 35% + EPSS 30% + KEV 25% + Exposure 15%',
    accent: 'amber' as const,
    icon: IconFlame
  },
  {
    step: '03',
    tag: 'FAIL-CLOSED VERDICT',
    title: 'Central Policy Gate Blocks Exploit Paths',
    body: 'Un-triaged KEV findings, hardcoded secrets, or unreachable control planes immediately return FAIL (exit 1). Risk acceptances require AppSec/Owner SoD approval with expiry caps.',
    meta: 'Segregation of Duties  \u00B7  Immutable Audit Trail',
    accent: 'emerald' as const,
    icon: IconShieldCheck
  },
  {
    step: '04',
    tag: 'SUPPLY CHAIN + EVIDENCE',
    title: 'Cosign v3 Digests, SBOM Search & One-Click PDF',
    body: 'Pin production deploys to immutable sha256 digests, trace new CVEs across every microservice SBOM in one query, and export SHA-256 verified Markdown or PDF audit packages.',
    meta: 'CycloneDX 1.6  \u00B7  SPDX 2.3  \u00B7  Sigstore Rekor',
    accent: 'amber' as const,
    icon: IconFileDescription
  }
];

function StickyStageCard({
  stage,
  index,
  total,
  progress,
  disabled
}: {
  stage: (typeof PIPELINE_STAGES)[number];
  index: number;
  total: number;
  progress: MotionValue<number>;
  disabled: boolean;
}) {
  const Icon = stage.icon;
  const targetScale = 1 - (total - 1 - index) * 0.035;
  const rangeStart = index / total;
  const scale = useTransform(progress, [rangeStart, 1], [1, targetScale]);

  return (
    <div
      style={{ top: `${96 + index * 24}px` }}
      className='sticky mb-6 last:mb-0'
    >
      <motion.div style={disabled ? undefined : { scale, transformOrigin: 'center top' }}>
        <GlassSurface
          borderRadius={24}
          intensity={9}
          className='border-white/[0.13] bg-[#0B0F14]/90 p-6 sm:p-8'
        >
          <div className='flex flex-wrap items-start justify-between gap-4'>
            <div className='flex items-center gap-3'>
              <span
                className={cn(
                  'flex h-11 w-11 items-center justify-center rounded-xl border',
                  stage.accent === 'amber'
                    ? 'border-amber-300/35 bg-amber-400/15 text-amber-200'
                    : 'border-emerald-400/35 bg-emerald-500/15 text-emerald-300'
                )}
              >
                <Icon className='h-5 w-5' />
              </span>
              <div>
                <div className='font-mono text-[11px] tracking-wider text-amber-200/90 uppercase'>
                  Stage {stage.step} {'\u00B7'} {stage.tag}
                </div>
                <h3 className='mt-0.5 text-lg font-semibold text-zinc-50 sm:text-xl'>{stage.title}</h3>
              </div>
            </div>
            <span className='font-mono text-3xl font-semibold text-white/10 tabular-nums sm:text-4xl'>
              {stage.step}
            </span>
          </div>
          <p className='mt-4 max-w-3xl text-sm leading-relaxed text-zinc-300'>{stage.body}</p>
          <div className='mt-5 border-t border-white/[0.07] pt-3 font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-wide text-zinc-400'>
            {stage.meta}
          </div>
        </GlassSurface>
      </motion.div>
    </div>
  );
}

export function StickyPipelineStack() {
  const ref = useRef<HTMLDivElement>(null);
  const reduced = useReducedMotion();
  const hydrated = useIsHydrated();
  const { scrollYProgress } = useScroll({
    target: ref,
    offset: ['start start', 'end end']
  });
  const disabled = !hydrated || Boolean(reduced);

  return (
    <section ref={ref} className='relative border-t border-white/[0.06] bg-[#07090D] py-24 lg:py-32'>
      <div className='mx-auto max-w-5xl px-4'>
        <div className='mb-12 max-w-2xl'>
          <div className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-[0.22em] text-zinc-400 uppercase'>
            <span className='text-amber-200/80'>01B</span> {'\u2014'} PIPELINE CHOREOGRAPHY
          </div>
          <h2 className='mt-2 font-[family-name:var(--font-outfit)] text-[clamp(1.75rem,3vw,2.5rem)] font-semibold tracking-[-0.03em] text-zinc-50'>
            Four stages from commit to verified deploy.
          </h2>
          <p className='mt-3 text-sm text-zinc-300'>
            Scroll through the exact trust chain enforced on every pull request and release.
          </p>
        </div>
        <div className='relative'>
          {PIPELINE_STAGES.map((stage, idx) => (
            <StickyStageCard
              key={stage.step}
              stage={stage}
              index={idx}
              total={PIPELINE_STAGES.length}
              progress={scrollYProgress}
              disabled={disabled}
            />
          ))}
        </div>
      </div>
    </section>
  );
}

