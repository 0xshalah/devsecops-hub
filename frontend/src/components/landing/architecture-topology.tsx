'use client';

import { useState, useSyncExternalStore } from 'react';
import { motion, useReducedMotion } from 'motion/react';
import {
  IconCheck,
  IconDatabase,
  IconGitBranch,
  IconLock,
  IconRobot,
  IconShieldLock,
  IconX
} from '@tabler/icons-react';
import { StabiloHighlight } from './crayon-typography';
import { GlassSurface } from './glass-primitives';
import { cn } from '@/lib/utils';

const emptySubscribe = () => () => {};
function useIsHydrated() {
  return useSyncExternalStore(emptySubscribe, () => true, () => false);
}

type NodeId = 'ci' | 'control' | 'db' | 'mcp';
type RoleId = 'owner' | 'appsec' | 'developer' | 'auditor';

const TOPOLOGY_NODES: Record<
  NodeId,
  {
    title: string;
    short: string;
    badge: string;
    summary: string;
    guarantees: string[];
    icon: typeof IconShieldLock;
  }
> = {
  ci: {
    title: 'CI/CD Pipelines & Scanners',
    short: 'CI / Scanners',
    badge: 'HMAC-256 + Anti-Replay',
    summary:
      'GitHub Actions and Jenkins push SARIF 2.1.0, CycloneDX/SPDX SBOMs, and Cosign v3 bundles signed with cryptographic timestamps and delivery deduplication.',
    guarantees: [
      'Idempotent pipeline ingestion prevents duplicate findings on CI retries',
      'Strict immutable sha256 digest enforcement (mutable :latest tags rejected)',
      'Fail-closed gate halts release if the control plane is unreachable'
    ],
    icon: IconGitBranch
  },
  control: {
    title: 'Audited Security Control Plane',
    short: 'Security Control Plane',
    badge: 'Zero-Trust Enforcement',
    summary:
      'Single enforcement boundary for every mutation and sensitive read: server-verified sessions, granular role policies, egress SSRF validation, and authenticated encryption.',
    guarantees: [
      'Strict cross-tenant isolation across every API resource',
      'DNS-aware egress guard blocks private metadata networks & redirects',
      'Atomic immutable audit entries recorded on every state transition'
    ],
    icon: IconShieldLock
  },
  db: {
    title: 'Database RLS & Private Artifact Vault',
    short: 'Database RLS + Vault',
    badge: 'Zero Direct Client Writes',
    summary:
      'Database-enforced Row-Level Security across all tenant records, read-only live run streams, and private compressed SARIF/SBOM artifact storage.',
    guarantees: [
      'Direct client writes disabled at the database permission layer',
      'Encrypted credentials & signing keys isolated strictly server-side',
      'Hardened attachment download headers with SHA-256 integrity checks'
    ],
    icon: IconDatabase
  },
  mcp: {
    title: 'Thin-Wrapper MCP AI Agents',
    short: 'MCP AI Agents',
    badge: 'Zero Data-Layer Bypass',
    summary:
      'Cursor, Claude Code, and OpenCode connect over Streamable HTTP or stdio using hashed, least-privilege scoped tokens routed strictly through the control plane.',
    guarantees: [
      'Zero direct database credentials or raw SQL access',
      'Segregation of Duties prevents agents from approving risk waivers',
      'Instant token revocation with full per-token audit attribution'
    ],
    icon: IconRobot
  }
};

const ROLE_MATRIX: Record<
  RoleId,
  {
    label: string;
    scope: string;
    checks: { action: string; allowed: boolean }[];
  }
> = {
  owner: {
    label: 'Owner',
    scope: 'Full workspace governance, security guardrails & membership control',
    checks: [
      { action: 'Approve Risk Acceptance & False Positive', allowed: true },
      { action: 'Modify Egress Allowlist & Retention', allowed: true },
      { action: 'Export Audit Evidence (MD / PDF)', allowed: true },
      { action: 'Issue & Revoke Scoped MCP Tokens', allowed: true }
    ]
  },
  appsec: {
    label: 'AppSec',
    scope: 'Policy gates, risk triage, supply chain & alert routing',
    checks: [
      { action: 'Approve Risk Acceptance & False Positive', allowed: true },
      { action: 'Modify Egress Allowlist & Retention', allowed: false },
      { action: 'Export Audit Evidence (MD / PDF)', allowed: true },
      { action: 'Issue & Revoke Scoped MCP Tokens', allowed: true }
    ]
  },
  developer: {
    label: 'Developer',
    scope: 'Remediation workflow & scan-only pipeline triggers',
    checks: [
      { action: 'Move Finding to In Progress / Resolved', allowed: true },
      { action: 'Approve Risk Acceptance (SoD Guard)', allowed: false },
      { action: 'Export Audit Evidence (MD / PDF)', allowed: false },
      { action: 'Manage Workspace Connectors & Logs', allowed: false }
    ]
  },
  auditor: {
    label: 'Auditor',
    scope: 'Strict read-only inspection & compliance evidence export',
    checks: [
      { action: 'Read Findings, SBOMs, Cosign & Audit Logs', allowed: true },
      { action: 'Export Audit Evidence (MD / PDF)', allowed: true },
      { action: 'Triage Findings or Mutate Policies', allowed: false },
      { action: 'Ingest Artifacts or Trigger CI Scans', allowed: false }
    ]
  }
};

export function ArchitectureTopology() {
  const [activeNode, setActiveNode] = useState<NodeId>('control');
  const [activeRole, setActiveRole] = useState<RoleId>('appsec');
  const reduced = useReducedMotion();
  const hydrated = useIsHydrated();
  const animateBeams = hydrated && !reduced;

  const node = TOPOLOGY_NODES[activeNode];
  const role = ROLE_MATRIX[activeRole];
  const ActiveIcon = node.icon;

  return (
    <div className='space-y-8'>
      <div className='max-w-2xl'>
        <div className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-[0.22em] text-zinc-400 uppercase'>
          <span className='text-amber-200/80'>03</span> {'\u2014'} SECURITY ARCHITECTURE
        </div>
        <h2 className='mt-2 font-[family-name:var(--font-outfit)] text-[clamp(1.75rem,3vw,2.5rem)] font-semibold tracking-[-0.03em] text-zinc-50'>
          Layered tenant isolation, <StabiloHighlight tone='emerald'>zero client bypass</StabiloHighlight>.
        </h2>
      </div>

      {/* 3 Trust Boundary Cards */}
      <div className='grid gap-4 md:grid-cols-3'>
        <GlassSurface borderRadius={18} intensity={6} className='p-5'>
          <div className='flex items-center gap-2 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-amber-200/90'>
            <IconLock className='h-3.5 w-3.5 text-emerald-400' />
            TRUST BOUNDARY 01
          </div>
          <h3 className='mt-3 font-[family-name:var(--font-outfit)] text-base font-semibold text-zinc-100'>
            Zero-Trust Tenant Isolation
          </h3>
          <p className='mt-2 text-xs leading-relaxed text-zinc-300'>
            Server-managed HttpOnly sessions paired with database-enforced Row-Level Security. Direct client writes are disabled so every state change flows through an audited control plane.
          </p>
        </GlassSurface>

        <GlassSurface borderRadius={18} intensity={6} className='p-5'>
          <div className='flex items-center gap-2 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-amber-200/90'>
            <IconLock className='h-3.5 w-3.5 text-emerald-400' />
            TRUST BOUNDARY 02
          </div>
          <h3 className='mt-3 font-[family-name:var(--font-outfit)] text-base font-semibold text-zinc-100'>
            Egress Guard &amp; <span className='whitespace-nowrap'>AES-256-GCM</span>
          </h3>
          <p className='mt-2 text-xs leading-relaxed text-zinc-300'>
            Every webhook and CI connector URL undergoes DNS-aware SSRF validation with strict redirect blocking. Credentials are encrypted at rest with authenticated AES-256-GCM and masked across all responses.
          </p>
        </GlassSurface>

        <GlassSurface borderRadius={18} intensity={6} className='p-5'>
          <div className='flex items-center gap-2 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-amber-200/90'>
            <IconLock className='h-3.5 w-3.5 text-emerald-400' />
            TRUST BOUNDARY 03
          </div>
          <h3 className='mt-3 font-[family-name:var(--font-outfit)] text-base font-semibold text-zinc-100'>
            Continuous ASVS v5.0 Assurance
          </h3>
          <p className='mt-2 text-xs leading-relaxed text-zinc-300'>
            Continuously verified against OWASP ASVS v5.0 controls{'\u2014'}enforcing Segregation of Duties, strict cross-tenant isolation, safe artifact handling, and immutable audit trails.
          </p>
        </GlassSurface>
      </div>

      {/* Interactive SVG LaserFlow Topology */}
      <GlassSurface borderRadius={24} intensity={8} className='p-5 sm:p-8'>
        <div className='flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.08] pb-4'>
          <div>
            <div className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-wider text-emerald-300 uppercase'>
              Interactive Trust-Boundary Topology
            </div>
            <p className='mt-1 text-xs text-zinc-300'>
              Select any node to inspect its cryptographic boundary and OWASP ASVS v5.0 enforcement.
            </p>
          </div>
          <span className='inline-flex items-center gap-1.5 font-[family-name:var(--font-jetbrains-mono)] text-[10px] tracking-[0.18em] text-zinc-400 uppercase'>
            <IconLock className='h-3 w-3 text-amber-200/80' />
            ZERO CLIENT BYPASS
          </span>
        </div>

        <div className='relative mt-6'>
          <svg
            viewBox='0 0 880 120'
            aria-hidden='true'
            className='pointer-events-none hidden h-24 w-full md:block'
          >
            <path d='M 150 60 L 350 60' stroke='rgba(255,255,255,0.1)' strokeWidth='2' fill='none' />
            <motion.path
              d='M 150 60 L 350 60'
              stroke='#10B981'
              strokeWidth='2.5'
              strokeDasharray='12 18'
              fill='none'
              initial={false}
              animate={animateBeams ? { strokeDashoffset: [30, 0] } : undefined}
              transition={animateBeams ? { duration: 1.4, repeat: Infinity, ease: 'linear' } : undefined}
            />
            <path d='M 530 60 L 730 60' stroke='rgba(255,255,255,0.1)' strokeWidth='2' fill='none' />
            <motion.path
              d='M 530 60 L 730 60'
              stroke='#F59E0B'
              strokeWidth='2.5'
              strokeDasharray='12 18'
              fill='none'
              initial={false}
              animate={animateBeams ? { strokeDashoffset: [30, 0] } : undefined}
              transition={animateBeams ? { duration: 1.4, repeat: Infinity, ease: 'linear' } : undefined}
            />
            <path d='M 440 112 L 440 72' stroke='rgba(16,185,129,0.55)' strokeWidth='2' strokeDasharray='4 6' fill='none' />
            <path d='M 520 105 Q 640 112, 740 82' stroke='rgba(244,63,94,0.45)' strokeWidth='1.5' strokeDasharray='4 6' fill='none' />
          </svg>

          <div className='grid gap-3 md:-mt-20 md:grid-cols-4'>
            {(['ci', 'control', 'db', 'mcp'] as NodeId[]).map((id) => {
              const n = TOPOLOGY_NODES[id];
              const Icon = n.icon;
              const selected = activeNode === id;
              return (
                <button
                  key={id}
                  type='button'
                  onClick={() => setActiveNode(id)}
                  aria-pressed={selected}
                  className={cn(
                    'flex cursor-pointer flex-col items-start rounded-2xl border p-4 text-left transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80',
                    selected
                      ? 'border-emerald-400/55 bg-[#0E161B]/95 shadow-[0_0_28px_rgba(16,185,129,0.2)]'
                      : 'border-white/[0.1] bg-[#0B0F14]/85 hover:border-white/[0.22]'
                  )}
                >
                  <div className='flex w-full items-center justify-between'>
                    <span
                      className={cn(
                        'flex h-9 w-9 items-center justify-center rounded-xl border',
                        selected
                          ? 'border-emerald-400/40 bg-emerald-500/20 text-emerald-200'
                          : 'border-white/10 bg-white/[0.04] text-zinc-300'
                      )}
                    >
                      <Icon className='h-4 w-4' />
                    </span>
                    {selected && (
                      <span className='rounded-[3px] border border-emerald-500/25 bg-emerald-500/[0.07] px-1.5 py-0.5 font-[family-name:var(--font-jetbrains-mono)] text-[9px] font-medium tracking-wider text-emerald-300 uppercase'>
                        ACTIVE
                      </span>
                    )}
                  </div>
                  <div className='mt-3 text-sm font-semibold text-zinc-50'>{n.short}</div>
                  <div className='mt-0.5 font-[family-name:var(--font-jetbrains-mono)] text-[10px] text-amber-200/85'>
                    {n.badge}
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        <div className='mt-5 grid gap-4 rounded-2xl border border-white/[0.09] bg-black/45 p-5 md:grid-cols-5'>
          <div className='md:col-span-2'>
            <div className='flex items-center gap-2 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-amber-200'>
              <ActiveIcon className='h-4 w-4 text-emerald-400' />
              {node.badge}
            </div>
            <h3 className='mt-2 text-base font-semibold text-zinc-50'>{node.title}</h3>
            <p className='mt-2 text-xs leading-relaxed text-zinc-300'>{node.summary}</p>
          </div>
          <div className='space-y-2 md:col-span-3'>
            <div className='font-[family-name:var(--font-jetbrains-mono)] text-[10px] tracking-wider text-zinc-400 uppercase'>
              Enforced Security Guarantees
            </div>
            {node.guarantees.map((g) => (
              <div
                key={g}
                className='flex items-start gap-2.5 rounded-xl border border-white/[0.07] bg-white/[0.02] px-3.5 py-2.5 text-xs text-zinc-200'
              >
                <IconCheck className='mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400' />
                <span>{g}</span>
              </div>
            ))}
          </div>
        </div>
      </GlassSurface>

      {/* Interactive 4-Role Central RBAC Matrix */}
      <GlassSurface borderRadius={22} intensity={7} className='p-5 sm:p-6'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div>
            <div className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-wider text-amber-300 uppercase'>
              Role-Based Segregation of Duties
            </div>
            <p className='mt-1 text-xs text-zinc-300'>{role.scope}</p>
          </div>
          <div
            role='tablist'
            aria-label='Workspace RBAC roles'
            className='flex flex-wrap gap-1.5 rounded-full border border-white/[0.1] bg-black/40 p-1'
          >
            {(['owner', 'appsec', 'developer', 'auditor'] as RoleId[]).map((rid) => (
              <button
                key={rid}
                role='tab'
                type='button'
                aria-selected={activeRole === rid}
                onClick={() => setActiveRole(rid)}
                className={cn(
                  'min-h-[44px] cursor-pointer rounded-full px-4 py-2 text-xs font-medium transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80 sm:min-h-[36px] sm:py-1.5',
                  activeRole === rid
                    ? 'border border-amber-300/45 bg-amber-400/20 text-amber-100'
                    : 'text-zinc-300 hover:text-zinc-50'
                )}
              >
                {ROLE_MATRIX[rid].label}
              </button>
            ))}
          </div>
        </div>

        <div className='mt-4 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4'>
          {role.checks.map((c) => (
            <div
              key={c.action}
              className={cn(
                'flex items-start gap-2 rounded-xl border p-3 text-xs',
                c.allowed
                  ? 'border-emerald-500/25 bg-emerald-500/[0.06] text-emerald-100'
                  : 'border-rose-500/25 bg-rose-500/[0.06] text-rose-200'
              )}
            >
              {c.allowed ? (
                <IconCheck className='mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400' />
              ) : (
                <IconX className='mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-400' />
              )}
              <div>
                <div className='font-medium'>{c.action}</div>
                <div className='mt-0.5 font-[family-name:var(--font-jetbrains-mono)] text-[10px] opacity-80'>
                  {c.allowed ? 'ALLOWED' : 'DENIED BY POLICY'}
                </div>
              </div>
            </div>
          ))}
        </div>
      </GlassSurface>
    </div>
  );
}
