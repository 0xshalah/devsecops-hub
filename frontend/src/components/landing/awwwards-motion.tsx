'use client';

import React, { useMemo, useRef, useState, useSyncExternalStore } from 'react';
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
import { useI18n } from '@/components/i18n/locale-provider';
import type { DictKey, Translator } from '@/lib/i18n/config';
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
const MANIFESTO_TOKEN_KEYS: { key: DictKey; style?: 'bracket' | 'stabilo' }[] = [
  { key: 'landingExtras.manifesto.word.security' },
  { key: 'landingExtras.manifesto.word.teams' },
  { key: 'landingExtras.manifesto.word.drown' },
  { key: 'landingExtras.manifesto.word.in' },
  { key: 'landingExtras.manifesto.word.flat' },
  { key: 'landingExtras.manifesto.word.cvss' },
  { key: 'landingExtras.manifesto.word.alerts' },
  { key: 'landingExtras.manifesto.word.brand' },
  { key: 'landingExtras.manifesto.word.brandHub' },
  { key: 'landingExtras.manifesto.word.correlates' },
  { key: 'landingExtras.manifesto.word.sarif', style: 'bracket' },
  { key: 'landingExtras.manifesto.word.epss', style: 'bracket' },
  { key: 'landingExtras.manifesto.word.kev', style: 'stabilo' },
  { key: 'landingExtras.manifesto.word.and' },
  { key: 'landingExtras.manifesto.word.immutable' },
  { key: 'landingExtras.manifesto.word.cosign', style: 'bracket' },
  { key: 'landingExtras.manifesto.word.so' },
  { key: 'landingExtras.manifesto.word.only' },
  { key: 'landingExtras.manifesto.word.exploitPaths', style: 'stabilo' },
  { key: 'landingExtras.manifesto.word.block' },
  { key: 'landingExtras.manifesto.word.production' }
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
  const { t } = useI18n();
  const ref = useRef<HTMLDivElement>(null);
  const reduced = useReducedMotion();
  const hydrated = useIsHydrated();
  const { scrollYProgress } = useScroll({
    target: ref,
    offset: ['start 0.85', 'end 0.45']
  });
  const disabled = !hydrated || Boolean(reduced);
  const tokens = useMemo(
    () => MANIFESTO_TOKEN_KEYS.map((tok) => ({ word: t(tok.key), style: tok.style })),
    [t]
  );

  return (
    <section ref={ref} className='relative border-b border-white/[0.06] bg-[#07090D] py-24 lg:py-32'>
      <div className='mx-auto max-w-5xl px-4'>
        <div className='mb-5 font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-[0.22em] text-zinc-400 uppercase'>
          <span className='text-amber-200/80'>00</span> {t('landingExtras.separator')}{' '}
          {t('landingExtras.manifesto.kicker')}
        </div>
        <p className='text-2xl leading-[1.45] font-medium tracking-tight text-zinc-100 sm:text-4xl sm:leading-[1.42]'>
          {tokens.map((tok, idx) => (
            <ManifestoWord
              key={`${tok.word}-${idx}`}
              token={tok}
              index={idx}
              total={tokens.length}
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
interface PipelineStage {
  step: string;
  tag: string;
  title: string;
  body: string;
  meta: string;
  accent: 'emerald' | 'amber';
  icon: typeof IconTerminal2;
}

function buildPipelineStages(t: Translator): PipelineStage[] {
  return [
    {
      step: '01',
      tag: t('landingExtras.pipeline.stage1.tag'),
      title: t('landingExtras.pipeline.stage1.title'),
      body: t('landingExtras.pipeline.stage1.body'),
      meta: t('landingExtras.pipeline.stage1.meta'),
      accent: 'emerald',
      icon: IconTerminal2
    },
    {
      step: '02',
      tag: t('landingExtras.pipeline.stage2.tag'),
      title: t('landingExtras.pipeline.stage2.title'),
      body: t('landingExtras.pipeline.stage2.body'),
      meta: t('landingExtras.pipeline.stage2.meta'),
      accent: 'amber',
      icon: IconFlame
    },
    {
      step: '03',
      tag: t('landingExtras.pipeline.stage3.tag'),
      title: t('landingExtras.pipeline.stage3.title'),
      body: t('landingExtras.pipeline.stage3.body'),
      meta: t('landingExtras.pipeline.stage3.meta'),
      accent: 'emerald',
      icon: IconShieldCheck
    },
    {
      step: '04',
      tag: t('landingExtras.pipeline.stage4.tag'),
      title: t('landingExtras.pipeline.stage4.title'),
      body: t('landingExtras.pipeline.stage4.body'),
      meta: t('landingExtras.pipeline.stage4.meta'),
      accent: 'amber',
      icon: IconFileDescription
    }
  ];
}

function StickyStageCard({
  stage,
  index,
  total,
  progress,
  disabled
}: {
  stage: PipelineStage;
  index: number;
  total: number;
  progress: MotionValue<number>;
  disabled: boolean;
}) {
  const { t } = useI18n();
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
                  {t('landingExtras.pipeline.stage')} {stage.step} {'\u00B7'} {stage.tag}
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
  const { t } = useI18n();
  const ref = useRef<HTMLDivElement>(null);
  const reduced = useReducedMotion();
  const hydrated = useIsHydrated();
  const { scrollYProgress } = useScroll({
    target: ref,
    offset: ['start start', 'end end']
  });
  const disabled = !hydrated || Boolean(reduced);
  const stages = useMemo(() => buildPipelineStages(t), [t]);

  return (
    <section ref={ref} className='relative border-t border-white/[0.06] bg-[#07090D] py-24 lg:py-32'>
      <div className='mx-auto max-w-5xl px-4'>
        <div className='mb-12 max-w-2xl'>
          <div className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-[0.22em] text-zinc-400 uppercase'>
            <span className='text-amber-200/80'>01B</span> {t('landingExtras.separator')}{' '}
            {t('landingExtras.pipeline.kicker')}
          </div>
          <h2 className='mt-2 font-[family-name:var(--font-outfit)] text-[clamp(1.75rem,3vw,2.5rem)] font-semibold tracking-[-0.03em] text-zinc-50'>
            {t('landingExtras.pipeline.title')}
          </h2>
          <p className='mt-3 text-sm text-zinc-300'>
            {t('landingExtras.pipeline.body')}
          </p>
        </div>
        <div className='relative'>
          {stages.map((stage, idx) => (
            <StickyStageCard
              key={stage.step}
              stage={stage}
              index={idx}
              total={stages.length}
              progress={scrollYProgress}
              disabled={disabled}
            />
          ))}
        </div>
      </div>
    </section>
  );
}
