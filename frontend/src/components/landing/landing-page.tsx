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

const NAV_LINKS = [
  { label: 'Capabilities', href: '#capabilities' },
  { label: 'Policy Sandbox', href: '#sandbox' },
  { label: 'Architecture', href: '#architecture' },
  { label: 'Docs', href: '/docs' }
];

export function LandingPage({
  isAuthenticated = false,
  allowSelfSignup = false
}: {
  isAuthenticated?: boolean;
  allowSelfSignup?: boolean;
}) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const primaryHref = isAuthenticated ? '/dashboard/overview' : '/login';
  const primaryLabel = isAuthenticated ? 'Open Console' : 'Launch Control Plane';
  const signupHref = allowSelfSignup ? '/register' : '/setup';
  const signupLabel = allowSelfSignup ? 'Create Account' : 'Initialize Workspace';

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
            aria-label='Primary navigation'
            className='hidden items-center gap-7 md:flex'
          >
            {NAV_LINKS.map((item) => (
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
          <div className='hidden items-center gap-3 md:flex'>
            <Link
              href='/login'
              className='inline-flex min-h-[44px] items-center rounded-lg px-3.5 text-xs font-medium text-zinc-300 transition-colors hover:text-zinc-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
            >
              Sign In
            </Link>
            <SpecularButton
              href={primaryHref}
              className='px-4 py-2 text-xs'
            >
              <span>{isAuthenticated ? 'Open Console' : 'Get Started'}</span>
              <IconArrowRight className='h-3.5 w-3.5' />
            </SpecularButton>
          </div>

          {/* Mobile Menu Toggle (44x44 touch target) */}
          <button
            type='button'
            aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={mobileMenuOpen}
            onClick={() => setMobileMenuOpen((v) => !v)}
            className='inline-flex h-11 w-11 cursor-pointer items-center justify-center rounded-xl border border-white/[0.1] bg-white/[0.03] text-zinc-200 transition-colors hover:border-white/[0.2] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80 md:hidden'
          >
            {mobileMenuOpen ? (
              <IconX className='h-5 w-5' />
            ) : (
              <IconMenu2 className='h-5 w-5' />
            )}
          </button>
        </div>

        {/* Mobile Glass Menu Drawer */}
        {mobileMenuOpen && (
          <div className='border-t border-white/[0.07] bg-[#07090D]/95 px-4 py-4 backdrop-blur-2xl md:hidden'>
            <GlassSurface borderRadius={18} intensity={6} className='p-4'>
              <nav aria-label='Mobile navigation' className='flex flex-col gap-1'>
                {NAV_LINKS.map((item) => (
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
                  Sign In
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
                <DecryptedText text='FAIL-CLOSED DEVSECOPS CONTROL PLANE' />
                <span className='h-px w-6 bg-amber-300/60' />
              </div>

              {/* Single Page H1 with Clamp & Tight Display Tracking */}
              <h1 className='mt-6 font-[family-name:var(--font-outfit)] text-[clamp(2.25rem,5.2vw,4.35rem)] leading-[1.05] font-semibold tracking-[-0.03em] text-zinc-50'>
                Block real exploit paths,{' '}
                <span className='font-[family-name:var(--font-playfair-display)] font-normal italic text-amber-200'>
                  not
                </span>{' '}
                <StabiloHighlight tone='amber'>alert noise</StabiloHighlight>.
              </h1>

              <p className='mx-auto mt-6 max-w-2xl text-base leading-relaxed text-zinc-300 sm:text-lg'>
                Correlate SARIF findings with FIRST EPSS, CISA KEV, CycloneDX SBOMs, and Cosign v3 digests inside one audited control plane{'\u2014'}so every release gate fails closed with cryptographic proof.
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
                  <span>Try Policy Gate Sandbox</span>
                </a>
              </div>

              {/* Compact Editorial Posture Strip */}
              <div className='mt-10 flex flex-wrap items-center justify-center gap-x-6 gap-y-2 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-zinc-400'>
                <span className='inline-flex items-center gap-2'>
                  <SplitFlapBadge text='FAIL-CLOSED' tone='emerald' />
                  <span>CI Exit-Code Enforcement</span>
                </span>
                <span className='hidden text-zinc-600 sm:inline'>{'\u00B7'}</span>
                <span>HMAC-SHA256 Signed Ingestion</span>
                <span className='hidden text-zinc-600 sm:inline'>{'\u00B7'}</span>
                <span>OWASP ASVS v5.0 Verified</span>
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
              <span className='text-amber-200/80'>01</span> {'\u2014'} CORE CAPABILITIES
            </div>
            <h2 className='mt-2 font-[family-name:var(--font-outfit)] text-[clamp(1.75rem,3vw,2.6rem)] font-semibold tracking-[-0.03em] text-zinc-50'>
              Built for AppSec rigor, designed for developer speed.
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
                    GATE ENGINE {'\u00B7'} EXIT 0 / 1
                  </span>
                </div>
                <h3 className='mt-5 font-[family-name:var(--font-outfit)] text-xl font-semibold tracking-[-0.02em] text-zinc-50 sm:text-2xl'>
                  Fail-Closed Policy Gate
                </h3>
                <p className='mt-2.5 max-w-xl text-sm leading-relaxed text-zinc-300'>
                  Evaluate every pull request and release candidate against central thresholds. Un-triaged KEV CVEs, leaked secrets, unsigned digests, or an unreachable control plane immediately halt deployment.
                </p>
              </div>

              {/* Mini Visual Status Bar */}
              <div className='mt-6 rounded-xl border border-white/[0.07] bg-black/45 p-4 font-[family-name:var(--font-jetbrains-mono)] text-[11px]'>
                <div className='flex flex-wrap items-center justify-between gap-2 text-zinc-300'>
                  <span>release/v2.14.0-rc3</span>
                  <span className='text-rose-300'>FAIL {'\u00B7'} 1 KEV BREACH</span>
                </div>
                <div className='mt-3 grid grid-cols-4 gap-1.5'>
                  <div className='h-1.5 rounded-[2px] bg-emerald-400/75' />
                  <div className='h-1.5 rounded-[2px] bg-emerald-400/75' />
                  <div className='h-1.5 rounded-[2px] bg-rose-400/85' />
                  <div className='h-1.5 rounded-[2px] bg-amber-300/60' />
                </div>
                <div className='mt-2.5 flex flex-wrap justify-between gap-2 text-[10px] text-zinc-400 tabular-nums'>
                  <span>SECRETS: 0</span>
                  <span>COSIGN: OK</span>
                  <span className='text-rose-300'>KEV: 1 BLOCK</span>
                  <span>EPSS MAX: 0.84</span>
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
                  RBVM Prioritization: EPSS + CISA KEV
                </h3>
                <p className='mt-2.5 text-sm leading-relaxed text-zinc-300'>
                  Move beyond flat CVSS severity. Weight every finding by exploit probability, active exploitation status, and internet exposure while keeping MTTR honest with persistent first-seen timestamps.
                </p>
              </div>
              <div className='mt-6 space-y-2 border-t border-white/[0.07] pt-4 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-zinc-300 tabular-nums'>
                <div className='flex justify-between'>
                  <span className='text-zinc-400'>CVSS + EPSS + KEV + Exposure</span>
                  <span className='text-amber-200'>0{'\u2013'}100 Score</span>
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
                  CycloneDX/SPDX SBOM &amp; Cosign Attestation
                </h3>
                <p className='mt-2.5 text-sm leading-relaxed text-zinc-300'>
                  Index every container and dependency PURL for instant zero-day blast-radius queries, and enforce immutable sha256 digests backed by Sigstore Rekor transparency logs.
                </p>
              </div>
              <div className='mt-6 rounded-lg border border-white/[0.07] bg-black/40 px-3 py-2 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-zinc-300'>
                sha256:9f86d081...e4b2 {'\u00B7'} Rekor Verified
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
                    SCOPED AGENT TOKENS
                  </span>
                </div>
                <h3 className='mt-5 font-[family-name:var(--font-outfit)] text-xl font-semibold tracking-[-0.02em] text-zinc-50 sm:text-2xl'>
                  Thin-Wrapper MCP Control Plane
                </h3>
                <p className='mt-2.5 max-w-xl text-sm leading-relaxed text-zinc-300'>
                  Let Cursor, Claude Code, or OpenCode inspect security posture and draft remediations through hashed, least-privilege tokens{'\u2014'}with zero direct database access and strict Segregation of Duties.
                </p>
              </div>

              {/* Mini Tool Call Snippet */}
              <div className='mt-6 overflow-x-auto rounded-xl border border-white/[0.07] bg-black/50 p-4 font-[family-name:var(--font-jetbrains-mono)] text-[11px] leading-relaxed text-zinc-300'>
                <span className='text-amber-200'>mcp.call</span>(
                <span className='text-emerald-300'>&apos;list_blocking_findings&apos;</span>,{' '}
                {'{ service: "payments-api", kev_only: true }'})
                <span className='text-zinc-500'> {'//'} audited &amp; scope-checked</span>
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
                  One-Click Audit Evidence MD/PDF
                </h3>
                <p className='mt-2.5 text-sm leading-relaxed text-zinc-300'>
                  Generate auditor-ready Markdown or PDF compliance packages containing policy verdicts, risk-acceptance approvals, SBOM digests, and SHA-256 package checksums in one click.
                </p>
              </div>
              <div className='mt-5 border-t border-white/[0.07] pt-3.5 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-zinc-400'>
                SHA-256 Checksum {'\u00B7'} Executive &amp; Auditor Export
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
                  Multi-Tenant Isolation &amp; Immutable Audit
                </h3>
                <p className='mt-2.5 text-sm leading-relaxed text-zinc-300'>
                  Database-enforced Row-Level Security, server-managed HttpOnly sessions, and append-only audit trails ensure every triage decision and risk waiver is attributable and tamper-evident.
                </p>
              </div>
              <div className='mt-5 border-t border-white/[0.07] pt-3.5 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-zinc-400'>
                Row-Level Security {'\u00B7'} Segregation of Duties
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
              <span className='text-amber-200/80'>02</span> {'\u2014'} INTERACTIVE SANDBOX
            </div>
            <h2 className='mt-2 font-[family-name:var(--font-outfit)] text-[clamp(1.75rem,3vw,2.6rem)] font-semibold tracking-[-0.03em] text-zinc-50'>
              Test the Fail-Closed Policy Gate live.
            </h2>
            <p className='mt-3 text-sm leading-relaxed text-zinc-300'>
              Tune the EPSS threshold, toggle CISA KEV or Cosign digest requirements, and switch release presets to inspect real-time RBVM scoring and gate verdicts.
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
              READY FOR PRODUCTION GATES
            </div>
            <h2 className='mx-auto mt-3 max-w-2xl font-[family-name:var(--font-outfit)] text-[clamp(1.75rem,3.4vw,2.75rem)] font-semibold tracking-[-0.03em] text-zinc-50'>
              Enforce risk-based releases before the next commit ships.
            </h2>
            <p className='mx-auto mt-4 max-w-xl text-sm leading-relaxed text-zinc-300'>
              Initialize your workspace in minutes, connect GitHub Actions or Jenkins via HMAC-signed ingestion, and start gating on real exploitability.
            </p>
            <div className='mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row'>
              <SpecularButton
                href={isAuthenticated ? '/dashboard/overview' : signupHref}
                className='w-full px-6 py-3 text-sm sm:w-auto'
              >
                <span>{isAuthenticated ? 'Open Console' : signupLabel}</span>
                <IconArrowRight className='h-4 w-4' />
              </SpecularButton>
              <Link
                href='/login'
                className='inline-flex min-h-[44px] w-full items-center justify-center rounded-xl border border-white/[0.12] bg-white/[0.03] px-6 py-3 text-sm font-medium text-zinc-200 transition-colors hover:border-amber-300/40 hover:text-amber-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80 sm:w-auto'
              >
                Sign In to Console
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
                Fail-closed security control plane for RBVM prioritization, software supply-chain attestation, and audited release gates.
              </p>
            </div>

            {/* Column 1: Product */}
            <div className='md:col-span-3'>
              <div className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-[0.18em] text-zinc-300 uppercase'>
                Product
              </div>
              <ul className='mt-4 space-y-2.5 text-xs text-zinc-400'>
                <li>
                  <a
                    href='#sandbox'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    Policy Gate Sandbox
                  </a>
                </li>
                <li>
                  <a
                    href='#pipeline'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    Pipeline Choreography
                  </a>
                </li>
                <li>
                  <a
                    href='#architecture'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    Security Architecture
                  </a>
                </li>
                <li>
                  <Link
                    href='/docs'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    Documentation
                  </Link>
                </li>
              </ul>
            </div>

            {/* Column 2: Capabilities */}
            <div className='md:col-span-3'>
              <div className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-[0.18em] text-zinc-300 uppercase'>
                Capabilities
              </div>
              <ul className='mt-4 space-y-2.5 text-xs text-zinc-400'>
                <li>
                  <a
                    href='#capabilities'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    Fail-Closed Policy Gate
                  </a>
                </li>
                <li>
                  <a
                    href='#capabilities'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    EPSS &amp; CISA KEV Scoring
                  </a>
                </li>
                <li>
                  <a
                    href='#capabilities'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    SBOM &amp; Cosign Attestation
                  </a>
                </li>
                <li>
                  <a
                    href='#capabilities'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    Thin-Wrapper MCP Agents
                  </a>
                </li>
              </ul>
            </div>

            {/* Column 3: Access */}
            <div className='md:col-span-2'>
              <div className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-[0.18em] text-zinc-300 uppercase'>
                Access
              </div>
              <ul className='mt-4 space-y-2.5 text-xs text-zinc-400'>
                <li>
                  <Link
                    href='/login'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    Sign In
                  </Link>
                </li>
                <li>
                  <Link
                    href='/setup'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    Workspace Setup
                  </Link>
                </li>
                <li>
                  <Link
                    href='/register'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    Registration Status
                  </Link>
                </li>
                <li>
                  <Link
                    href='/dashboard/overview'
                    className='inline-flex min-h-[32px] items-center rounded transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                  >
                    Open Console
                  </Link>
                </li>
              </ul>
            </div>
          </div>

          <div className='mt-12 flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.06] pt-6 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-zinc-500'>
            <span>DevSecOps Hub {'\u00B7'} Fail-Closed Security Control Plane</span>
            <span>SARIF 2.1.0 {'\u00B7'} CycloneDX 1.6 {'\u00B7'} Cosign v3 {'\u00B7'} ASVS v5.0</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
