'use client';

import { useState } from 'react';
import Link from 'next/link';
import {
  IconArrowRight,
  IconCpu,
  IconFileDescription,
  IconFlame,
  IconLock,
  IconMenu2,
  IconPackage,
  IconShieldCheck,
  IconShieldLock,
  IconX
} from '@tabler/icons-react';
import { LocaleToggle } from '@/components/i18n/locale-toggle';
import { useI18n } from '@/components/i18n/locale-provider';
import { ArchitectureTopology } from './architecture-topology';
import {
  PerspectiveHeroWrap,
  ScrollRevealManifesto,
  SplitFlapBadge,
  StickyPipelineStack,
  TextRollup
} from './awwwards-motion';
import {
  DotGridBackground,
  LogoLoop,
  ObsidianGrainOverlay,
  RadarBackground
} from './backgrounds-and-motion';
import { ControlPlanePreview } from './control-plane-preview';
import { DecryptedText, StabiloHighlight } from './crayon-typography';
import { GlassSurface, SpecularButton } from './glass-primitives';

const STANDARDS_MARQUEE = [
  'SARIF 2.1.0',
  'FIRST EPSS',
  'CISA KEV',
  'CYCLONEDX 1.6',
  'SPDX 2.3',
  'COSIGN V3',
  'SIGSTORE REKOR',
  'OWASP ASVS V5.0',
  'HMAC-SHA256',
  'AES-256-GCM'
];

export function LandingPage({
  isAuthenticated = false,
  allowSelfSignup = false
}: {
  isAuthenticated?: boolean;
  allowSelfSignup?: boolean;
}) {
  const { t } = useI18n();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const primaryHref = isAuthenticated ? '/dashboard/overview' : '/login';
  const primaryLabel = isAuthenticated ? t('common.openConsole') : t('landing.hero.cta.primary');
  const signupHref = allowSelfSignup ? '/register' : '/setup';
  const signupLabel = allowSelfSignup ? t('common.createAccount') : t('common.initializeWorkspace');

  const navLinks = [
    { label: t('landing.nav.capabilities'), href: '#capabilities' },
    { label: t('landing.nav.sandbox'), href: '#sandbox' },
    { label: t('landing.nav.architecture'), href: '#architecture' },
    { label: t('landing.nav.docs'), href: '/docs' }
  ];

  return (
    <div className='relative min-h-screen overflow-x-clip bg-[#07090D] text-zinc-100 selection:bg-amber-200/20 selection:text-amber-100'>
      <ObsidianGrainOverlay />

      {/* Sticky Obsidian Glass Navigation */}
      <header className='sticky top-0 z-40 border-b border-white/[0.06] bg-[#07090D]/80 backdrop-blur-xl'>
        <div className='mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6'>
          <Link
            href='/'
            className='flex min-h-[44px] items-center gap-2.5 rounded-lg px-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
          >
            <span className='flex h-8 w-8 items-center justify-center rounded-lg border border-amber-300/30 bg-amber-300/10 text-amber-200'>
              <IconShieldLock className='h-4 w-4' />
            </span>
            <span className='font-[family-name:var(--font-outfit)] text-sm font-semibold tracking-tight text-zinc-50'>
              DevSecOps Hub
            </span>
          </Link>

          {/* Desktop Nav */}
          <nav
            aria-label={t('landing.nav.aria.primary')}
            className='hidden items-center gap-7 md:flex'
          >
            {navLinks.map((item) => (
              <a
                key={item.href}
                href={item.href}
                className='rounded py-2 text-xs font-medium tracking-wide text-zinc-300 transition-colors hover:text-zinc-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
              >
                <TextRollup>{item.label}</TextRollup>
              </a>
            ))}
          </nav>

          {/* Desktop Actions */}
          <div className='hidden items-center gap-2 md:flex'>
            <LocaleToggle variant='landing' className='h-9' />
            <Link
              href='/login'
              className='inline-flex min-h-[44px] items-center rounded-lg px-3.5 text-xs font-medium text-zinc-300 transition-colors hover:text-zinc-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
            >
              {t('common.signIn')}
            </Link>
            <SpecularButton
              href={primaryHref}
              className='px-4 py-2 text-xs'
            >
              <span>{isAuthenticated ? t('common.openConsole') : t('common.getStarted')}</span>
              <IconArrowRight className='h-3.5 w-3.5' />
            </SpecularButton>
          </div>

          {/* Mobile Menu Toggle (44x44 touch target) */}
          <div className='flex items-center gap-2 md:hidden'>
            <LocaleToggle variant='landing' className='h-11' />
            <button
              type='button'
              aria-label={mobileMenuOpen ? t('landing.nav.closeMenu') : t('landing.nav.openMenu')}
              aria-expanded={mobileMenuOpen}
              onClick={() => setMobileMenuOpen((v) => !v)}
              className='inline-flex h-11 w-11 cursor-pointer items-center justify-center rounded-xl border border-white/[0.1] bg-white/[0.03] text-zinc-200 transition-colors hover:border-white/[0.2] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
            >
              {mobileMenuOpen ? (
                <IconX className='h-5 w-5' />
              ) : (
                <IconMenu2 className='h-5 w-5' />
              )}
            </button>
          </div>
        </div>

        {/* Mobile Glass Menu Drawer */}
        {mobileMenuOpen && (
          <div className='border-t border-white/[0.07] bg-[#07090D]/95 px-4 py-4 backdrop-blur-2xl md:hidden'>
            <GlassSurface borderRadius={18} intensity={6} className='p-4'>
              <nav aria-label={t('landing.nav.aria.mobile')} className='flex flex-col gap-1'>
                {navLinks.map((item) => (
                  <a
                    key={item.href}
                    href={item.href}
                    onClick={() => setMobileMenuOpen(false)}
                    className='flex min-h-[44px] items-center rounded-xl px-3 text-sm font-medium text-zinc-200 transition-colors hover:bg-white/[0.05] hover:text-zinc-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    {item.label}
                  </a>
                ))}
                <div className='my-2 border-t border-white/[0.07]' />
                <Link
                  href='/login'
                  onClick={() => setMobileMenuOpen(false)}
                  className='flex min-h-[44px] items-center rounded-xl px-3 text-sm font-medium text-zinc-200 transition-colors hover:bg-white/[0.05] hover:text-zinc-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                >
                  {t('common.signIn')}
                </Link>
                <div className='pt-2'>
                  <SpecularButton
                    href={primaryHref}
                    className='w-full text-sm'
                  >
                    <span>{primaryLabel}</span>
                    <IconArrowRight className='h-4 w-4' />
                  </SpecularButton>
                </div>
              </nav>
            </GlassSurface>
          </div>
        )}
      </header>

      {/* Hero Section */}
      <PerspectiveHeroWrap>
        <section className='relative overflow-hidden border-b border-white/[0.06] pt-20 pb-24 lg:pt-28 lg:pb-32'>
          <RadarBackground />
          <DotGridBackground />

          <div className='relative z-10 mx-auto max-w-6xl px-4 sm:px-6'>
            <div className='mx-auto max-w-4xl text-center'>
              {/* Editorial Hairline Eyebrow */}
              <div className='inline-flex items-center gap-3 font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-[0.22em] text-zinc-400 uppercase'>
                <span className='h-px w-6 bg-amber-300/60' />
                <DecryptedText text={t('landing.hero.eyebrow')} />
                <span className='h-px w-6 bg-amber-300/60' />
              </div>

              {/* Single Page H1 with Clamp & Tight Display Tracking */}
              <h1 className='mt-6 font-[family-name:var(--font-outfit)] text-[clamp(2.25rem,5.2vw,4.35rem)] leading-[1.05] font-semibold tracking-[-0.03em] text-zinc-50'>
                {t('landing.hero.title.before')}{' '}
                <span className='font-[family-name:var(--font-playfair-display)] font-normal italic text-amber-200'>
                  {t('landing.hero.title.accent')}
                </span>{' '}
                <StabiloHighlight tone='amber'>{t('landing.hero.title.highlight')}</StabiloHighlight>.
              </h1>

              <p className='mx-auto mt-6 max-w-2xl text-base leading-relaxed text-zinc-300 sm:text-lg'>
                {t('landing.hero.subtitle')}
              </p>

              {/* Primary CTAs */}
              <div className='mt-9 flex flex-col items-center justify-center gap-3 sm:flex-row'>
                <SpecularButton
                  href={primaryHref}
                  className='w-full px-6 py-3 text-sm sm:w-auto'
                >
                  <span>{primaryLabel}</span>
                  <IconArrowRight className='h-4 w-4' />
                </SpecularButton>
                <a
                  href='#sandbox'
                  className='inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl border border-white/[0.12] bg-white/[0.03] px-6 py-3 text-sm font-medium text-zinc-200 transition-colors hover:border-amber-300/40 hover:text-amber-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80 sm:w-auto'
                >
                  <span>{t('landing.hero.cta.sandbox')}</span>
                </a>
              </div>

              {/* Compact Editorial Posture Strip */}
              <div className='mt-10 flex flex-wrap items-center justify-center gap-x-6 gap-y-2 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-zinc-400'>
                <span className='inline-flex items-center gap-2'>
                  <SplitFlapBadge text={t('landing.hero.posture.failClosed')} tone='emerald' />
                  <span>{t('landing.hero.posture.exitCode')}</span>
                </span>
                <span className='hidden text-zinc-600 sm:inline'>{'\u00B7'}</span>
                <span>{t('landing.hero.posture.hmac')}</span>
                <span className='hidden text-zinc-600 sm:inline'>{'\u00B7'}</span>
                <span>{t('landing.hero.posture.asvs')}</span>
              </div>
            </div>
          </div>
        </section>
      </PerspectiveHeroWrap>

      {/* Security Standards Marquee (IntersectionObserver paused off-screen) */}
      <LogoLoop items={STANDARDS_MARQUEE} />

      {/* Scroll Reveal Manifesto */}
      <ScrollRevealManifesto />

      {/* Section 01: Asymmetric 12-Column Editorial Bento Grid */}
      <section
        id='capabilities'
        className='relative border-b border-white/[0.06] py-24 lg:py-32'
      >
        <div className='mx-auto max-w-6xl px-4 sm:px-6'>
          <div className='mb-12 max-w-2xl'>
            <div className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-[0.22em] text-zinc-400 uppercase'>
              <span className='text-amber-200/80'>01</span> {'\u00B7'} {t('landing.capabilities.kicker')}
            </div>
            <h2 className='mt-2 font-[family-name:var(--font-outfit)] text-[clamp(1.75rem,3vw,2.6rem)] font-semibold tracking-[-0.03em] text-zinc-50'>
              {t('landing.capabilities.title')}
            </h2>
          </div>

          {/* 12-Column Asymmetric Bento: Row 1 (7+5), Row 2 (5+7), Row 3 (6+6) */}
          <div className='grid gap-4 lg:grid-cols-12'>
            {/* Row 1, Card 1 (7 cols): Fail-Closed Policy Gate (Focal Card) */}
            <GlassSurface
              borderRadius={22}
              intensity={8}
              className='flex flex-col justify-between border-white/[0.07] p-6 sm:p-8 lg:col-span-7'
            >
              <div>
                <div className='flex items-center justify-between gap-2'>
                  <span className='flex h-10 w-10 items-center justify-center rounded-xl border border-amber-300/30 bg-amber-300/10 text-amber-200'>
                    <IconShieldCheck className='h-5 w-5' />
                  </span>
                  <span className='font-[family-name:var(--font-jetbrains-mono)] text-[10px] tracking-[0.16em] text-zinc-400 uppercase'>
                    {t('landing.capabilities.gate.badge')}
                  </span>
                </div>
                <h3 className='mt-5 font-[family-name:var(--font-outfit)] text-xl font-semibold tracking-[-0.02em] text-zinc-50 sm:text-2xl'>
                  {t('landing.capabilities.gate.title')}
                </h3>
                <p className='mt-2.5 max-w-xl text-sm leading-relaxed text-zinc-300'>
                  {t('landing.capabilities.gate.body')}
                </p>
              </div>

              {/* Mini Visual Status Bar */}
              <div className='mt-6 rounded-xl border border-white/[0.07] bg-black/45 p-4 font-[family-name:var(--font-jetbrains-mono)] text-[11px]'>
                <div className='flex flex-wrap items-center justify-between gap-2 text-zinc-300'>
                  <span>release/v2.14.0-rc3</span>
                  <span className='text-rose-300'>{t('landing.capabilities.gate.run')}</span>
                </div>
                <div className='mt-3 grid grid-cols-4 gap-1.5'>
                  <div className='h-1.5 rounded-[2px] bg-emerald-400/75' />
                  <div className='h-1.5 rounded-[2px] bg-emerald-400/75' />
                  <div className='h-1.5 rounded-[2px] bg-rose-400/85' />
                  <div className='h-1.5 rounded-[2px] bg-amber-300/60' />
                </div>
                <div className='mt-2.5 flex flex-wrap justify-between gap-2 text-[10px] text-zinc-400 tabular-nums'>
                  <span>{t('landing.capabilities.gate.secrets')}</span>
                  <span>{t('landing.capabilities.gate.cosign')}</span>
                  <span className='text-rose-300'>{t('landing.capabilities.gate.kev')}</span>
                  <span>{t('landing.capabilities.gate.epss')}</span>
                </div>
              </div>
            </GlassSurface>

            {/* Row 1, Card 2 (5 cols): RBVM Prioritization */}
            <GlassSurface
              borderRadius={22}
              intensity={6}
              className='flex flex-col justify-between border-white/[0.07] p-6 sm:p-8 lg:col-span-5'
            >
              <div>
                <span className='flex h-10 w-10 items-center justify-center rounded-xl border border-white/[0.1] bg-white/[0.04] text-amber-200'>
                  <IconFlame className='h-5 w-5' />
                </span>
                <h3 className='mt-5 font-[family-name:var(--font-outfit)] text-xl font-semibold tracking-[-0.02em] text-zinc-50'>
                  {t('landing.capabilities.rbvm.title')}
                </h3>
                <p className='mt-2.5 text-sm leading-relaxed text-zinc-300'>
                  {t('landing.capabilities.rbvm.body')}
                </p>
              </div>
              <div className='mt-6 space-y-2 border-t border-white/[0.07] pt-4 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-zinc-300 tabular-nums'>
                <div className='flex justify-between'>
                  <span className='text-zinc-400'>{t('landing.capabilities.rbvm.formula')}</span>
                  <span className='text-amber-200'>{t('landing.capabilities.rbvm.score')}</span>
                </div>
              </div>
            </GlassSurface>

            {/* Row 2, Card 3 (5 cols): CycloneDX/SPDX SBOM & Cosign Attestation */}
            <GlassSurface
              borderRadius={22}
              intensity={6}
              className='flex flex-col justify-between border-white/[0.07] p-6 sm:p-8 lg:col-span-5'
            >
              <div>
                <span className='flex h-10 w-10 items-center justify-center rounded-xl border border-white/[0.1] bg-white/[0.04] text-amber-200'>
                  <IconPackage className='h-5 w-5' />
                </span>
                <h3 className='mt-5 font-[family-name:var(--font-outfit)] text-xl font-semibold tracking-[-0.02em] text-zinc-50'>
                  {t('landing.capabilities.sbom.title')}
                </h3>
                <p className='mt-2.5 text-sm leading-relaxed text-zinc-300'>
                  {t('landing.capabilities.sbom.body')}
                </p>
              </div>
              <div className='mt-6 rounded-lg border border-white/[0.07] bg-black/40 px-3 py-2 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-zinc-300'>
                {t('landing.capabilities.sbom.digest')}
              </div>
            </GlassSurface>

            {/* Row 2, Card 4 (7 cols): Thin-Wrapper MCP Control Plane */}
            <GlassSurface
              borderRadius={22}
              intensity={8}
              className='flex flex-col justify-between border-white/[0.07] p-6 sm:p-8 lg:col-span-7'
            >
              <div>
                <div className='flex items-center justify-between gap-2'>
                  <span className='flex h-10 w-10 items-center justify-center rounded-xl border border-amber-300/30 bg-amber-300/10 text-amber-200'>
                    <IconCpu className='h-5 w-5' />
                  </span>
                  <span className='font-[family-name:var(--font-jetbrains-mono)] text-[10px] tracking-[0.16em] text-zinc-400 uppercase'>
                    {t('landing.capabilities.mcp.badge')}
                  </span>
                </div>
                <h3 className='mt-5 font-[family-name:var(--font-outfit)] text-xl font-semibold tracking-[-0.02em] text-zinc-50 sm:text-2xl'>
                  {t('landing.capabilities.mcp.title')}
                </h3>
                <p className='mt-2.5 max-w-xl text-sm leading-relaxed text-zinc-300'>
                  {t('landing.capabilities.mcp.body')}
                </p>
              </div>

              {/* Mini Tool Call Snippet */}
              <div className='mt-6 overflow-x-auto rounded-xl border border-white/[0.07] bg-black/50 p-4 font-[family-name:var(--font-jetbrains-mono)] text-[11px] leading-relaxed text-zinc-300'>
                <span className='text-amber-200'>mcp.call</span>(
                <span className='text-emerald-300'>&apos;list_blocking_findings&apos;</span>,{' '}
                {'{ service: "payments-api", kev_only: true }'})
                <span className='text-zinc-500'> {'//'} {t('landing.capabilities.mcp.comment')}</span>
              </div>
            </GlassSurface>

            {/* Row 3, Card 5 (6 cols): One-Click Audit Evidence MD/PDF */}
            <GlassSurface
              borderRadius={22}
              intensity={6}
              className='flex flex-col justify-between border-white/[0.07] p-6 sm:p-8 lg:col-span-6'
            >
              <div>
                <span className='flex h-10 w-10 items-center justify-center rounded-xl border border-white/[0.1] bg-white/[0.04] text-amber-200'>
                  <IconFileDescription className='h-5 w-5' />
                </span>
                <h3 className='mt-5 font-[family-name:var(--font-outfit)] text-xl font-semibold tracking-[-0.02em] text-zinc-50'>
                  {t('landing.capabilities.evidence.title')}
                </h3>
                <p className='mt-2.5 text-sm leading-relaxed text-zinc-300'>
                  {t('landing.capabilities.evidence.body')}
                </p>
              </div>
              <div className='mt-5 border-t border-white/[0.07] pt-3.5 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-zinc-400'>
                {t('landing.capabilities.evidence.footer')}
              </div>
            </GlassSurface>

            {/* Row 3, Card 6 (6 cols): Multi-Tenant Isolation & Immutable Audit */}
            <GlassSurface
              borderRadius={22}
              intensity={6}
              className='flex flex-col justify-between border-white/[0.07] p-6 sm:p-8 lg:col-span-6'
            >
              <div>
                <span className='flex h-10 w-10 items-center justify-center rounded-xl border border-white/[0.1] bg-white/[0.04] text-amber-200'>
                  <IconLock className='h-5 w-5' />
                </span>
                <h3 className='mt-5 font-[family-name:var(--font-outfit)] text-xl font-semibold tracking-[-0.02em] text-zinc-50'>
                  {t('landing.capabilities.isolation.title')}
                </h3>
                <p className='mt-2.5 text-sm leading-relaxed text-zinc-300'>
                  {t('landing.capabilities.isolation.body')}
                </p>
              </div>
              <div className='mt-5 border-t border-white/[0.07] pt-3.5 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-zinc-400'>
                {t('landing.capabilities.isolation.footer')}
              </div>
            </GlassSurface>
          </div>
        </div>
      </section>

      {/* Section 02: Signature Interactive Moment */}
      <section
        id='sandbox'
        className='relative border-b border-white/[0.06] py-24 lg:py-32'
      >
        <div className='mx-auto max-w-6xl px-4 sm:px-6'>
          <div className='mb-10 max-w-2xl'>
            <div className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-[0.22em] text-zinc-400 uppercase'>
              <span className='text-amber-200/80'>02</span> {'\u00B7'} {t('landing.sandbox.kicker')}
            </div>
            <h2 className='mt-2 font-[family-name:var(--font-outfit)] text-[clamp(1.75rem,3vw,2.6rem)] font-semibold tracking-[-0.03em] text-zinc-50'>
              {t('landing.sandbox.title')}
            </h2>
            <p className='mt-3 text-sm leading-relaxed text-zinc-300'>
              {t('landing.sandbox.body')}
            </p>
          </div>
          <ControlPlanePreview />
        </div>
      </section>

      {/* Pipeline Choreography (Sticky Stack) */}
      <div id='pipeline'>
        <StickyPipelineStack />
      </div>

      {/* Section 03: Security Architecture & Trust Boundaries */}
      <section
        id='architecture'
        className='relative border-t border-white/[0.06] py-24 lg:py-32'
      >
        <div className='mx-auto max-w-6xl px-4 sm:px-6'>
          <ArchitectureTopology />
        </div>
      </section>

      {/* Final CTA Section */}
      <section className='relative border-t border-white/[0.06] py-24 lg:py-32'>
        <div className='mx-auto max-w-5xl px-4 sm:px-6'>
          <GlassSurface
            borderRadius={26}
            intensity={8}
            className='p-8 text-center sm:p-12'
          >
            <div className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-[0.22em] text-amber-200/90 uppercase'>
              {t('landing.cta.kicker')}
            </div>
            <h2 className='mx-auto mt-3 max-w-2xl font-[family-name:var(--font-outfit)] text-[clamp(1.75rem,3.4vw,2.75rem)] font-semibold tracking-[-0.03em] text-zinc-50'>
              {t('landing.cta.title')}
            </h2>
            <p className='mx-auto mt-4 max-w-xl text-sm leading-relaxed text-zinc-300'>
              {t('landing.cta.body')}
            </p>
            <div className='mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row'>
              <SpecularButton
                href={isAuthenticated ? '/dashboard/overview' : signupHref}
                className='w-full px-6 py-3 text-sm sm:w-auto'
              >
                <span>{isAuthenticated ? t('common.openConsole') : signupLabel}</span>
                <IconArrowRight className='h-4 w-4' />
              </SpecularButton>
              <Link
                href='/login'
                className='inline-flex min-h-[44px] w-full items-center justify-center rounded-xl border border-white/[0.12] bg-white/[0.03] px-6 py-3 text-sm font-medium text-zinc-200 transition-colors hover:border-amber-300/40 hover:text-amber-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80 sm:w-auto'
              >
                {t('common.signInToConsole')}
              </Link>
            </div>
          </GlassSurface>
        </div>
      </section>

      {/* Authoritative 3-Column Footer (Zero dead # links) */}
      <footer className='border-t border-white/[0.07] bg-[#05070B]'>
        <div className='mx-auto max-w-6xl px-4 py-14 sm:px-6 lg:py-16'>
          <div className='grid gap-10 md:grid-cols-12'>
            {/* Brand Statement */}
            <div className='md:col-span-4'>
              <Link
                href='/'
                className='inline-flex items-center gap-2.5 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
              >
                <span className='flex h-8 w-8 items-center justify-center rounded-lg border border-amber-300/30 bg-amber-300/10 text-amber-200'>
                  <IconShieldLock className='h-4 w-4' />
                </span>
                <span className='font-[family-name:var(--font-outfit)] text-sm font-semibold tracking-tight text-zinc-50'>
                  DevSecOps Hub
                </span>
              </Link>
              <p className='mt-3 max-w-xs text-xs leading-relaxed text-zinc-400'>
                {t('landing.footer.tagline')}
              </p>
            </div>

            {/* Column 1: Product */}
            <div className='md:col-span-3'>
              <div className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-[0.18em] text-zinc-300 uppercase'>
                {t('landing.footer.product')}
              </div>
              <ul className='mt-4 space-y-2.5 text-xs text-zinc-400'>
                <li>
                  <a
                    href='#sandbox'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    {t('landing.footer.product.sandbox')}
                  </a>
                </li>
                <li>
                  <a
                    href='#pipeline'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    {t('landing.footer.product.pipeline')}
                  </a>
                </li>
                <li>
                  <a
                    href='#architecture'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    {t('landing.footer.product.architecture')}
                  </a>
                </li>
                <li>
                  <Link
                    href='/docs'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    {t('common.documentation')}
                  </Link>
                </li>
              </ul>
            </div>

            {/* Column 2: Capabilities */}
            <div className='md:col-span-3'>
              <div className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-[0.18em] text-zinc-300 uppercase'>
                {t('landing.footer.capabilities')}
              </div>
              <ul className='mt-4 space-y-2.5 text-xs text-zinc-400'>
                <li>
                  <a
                    href='#capabilities'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    {t('landing.footer.capabilities.gate')}
                  </a>
                </li>
                <li>
                  <a
                    href='#capabilities'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    {t('landing.footer.capabilities.epss')}
                  </a>
                </li>
                <li>
                  <a
                    href='#capabilities'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    {t('landing.footer.capabilities.sbom')}
                  </a>
                </li>
                <li>
                  <a
                    href='#capabilities'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    {t('landing.footer.capabilities.mcp')}
                  </a>
                </li>
              </ul>
            </div>

            {/* Column 3: Access */}
            <div className='md:col-span-2'>
              <div className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-[0.18em] text-zinc-300 uppercase'>
                {t('landing.footer.access')}
              </div>
              <ul className='mt-4 space-y-2.5 text-xs text-zinc-400'>
                <li>
                  <Link
                    href='/login'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    {t('common.signIn')}
                  </Link>
                </li>
                <li>
                  <Link
                    href='/setup'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    {t('landing.footer.access.setup')}
                  </Link>
                </li>
                <li>
                  <Link
                    href='/register'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    {t('landing.footer.access.status')}
                  </Link>
                </li>
                <li>
                  <Link
                    href='/dashboard/overview'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    {t('common.openConsole')}
                  </Link>
                </li>
              </ul>
            </div>
          </div>

          <div className='mt-12 flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.06] pt-6 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-zinc-500'>
            <span>{t('landing.footer.legal')}</span>
            <span>SARIF 2.1.0 {'\u00B7'} CycloneDX 1.6 {'\u00B7'} Cosign v3 {'\u00B7'} ASVS v5.0</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
