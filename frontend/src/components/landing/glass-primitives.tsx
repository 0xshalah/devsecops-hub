'use client';

import React, { useId, useRef, useState, useSyncExternalStore } from 'react';
import Link from 'next/link';
import { cn } from '@/lib/utils';

const emptySubscribe = () => () => {};

function useSupportsSvgGlassRefraction() {
  return useSyncExternalStore(
    emptySubscribe,
    () => {
      if (typeof navigator === 'undefined') return false;
      const ua = navigator.userAgent;
      const isChromium = /Chrome\/|Edg\/|Chromium\//.test(ua) && !/Mobile|Android|iPhone|iPad/.test(ua);
      return isChromium;
    },
    () => false
  );
}

/**
 * Bulletproof Cross-Browser Liquid Glass surface.
 * Uses SVG feDisplacementMap refraction on Chromium desktop, and falls back to
 * high-craft CSS glass (blur(20px) saturate(160%), inner specular top-edge)
 * on Safari, iOS, and Firefox.
 */
export function GlassSurface({
  children,
  className,
  borderRadius = 20,
  intensity = 10,
  tone = 'neutral'
}: {
  children: React.ReactNode;
  className?: string;
  borderRadius?: number;
  intensity?: number;
  tone?: 'neutral' | 'emerald' | 'rose';
}) {
  const filterId = useId().replace(/:/g, '');
  const supportsSvg = useSupportsSvgGlassRefraction();

  const toneBorder =
    tone === 'emerald'
      ? 'border-emerald-400/35'
      : tone === 'rose'
        ? 'border-rose-400/35'
        : 'border-white/[0.08]';

  const toneGradient =
    tone === 'emerald'
      ? 'radial-gradient(110% 80% at 15% 0%, rgba(16,185,129,0.22), transparent 58%), radial-gradient(70% 60% at 90% 100%, rgba(253,230,138,0.08), transparent 60%)'
      : tone === 'rose'
        ? 'radial-gradient(110% 80% at 15% 0%, rgba(244,63,94,0.22), transparent 58%), radial-gradient(70% 60% at 90% 100%, rgba(245,158,11,0.08), transparent 60%)'
        : 'radial-gradient(120% 80% at 12% 0%, rgba(16,185,129,0.12), transparent 52%), radial-gradient(80% 70% at 88% 100%, rgba(253,230,138,0.08), transparent 55%)';

  return (
    <div
      style={{
        borderRadius,
        backgroundColor: 'rgba(11, 15, 20, 0.72)',
        backdropFilter: 'blur(20px) saturate(160%)',
        WebkitBackdropFilter: 'blur(20px) saturate(160%)',
        boxShadow:
          '0 12px 44px rgba(0,0,0,0.55), inset 0 1px 0 rgba(255,255,255,0.14)'
      }}
      className={cn('relative overflow-hidden border transition-colors duration-300', toneBorder, className)}
    >
      {supportsSvg && (
        <svg className='pointer-events-none absolute h-0 w-0' aria-hidden='true'>
          <defs>
            <filter id={`liquid-glass-${filterId}`} x='-5%' y='-5%' width='110%' height='110%'>
              <feTurbulence
                type='fractalNoise'
                baseFrequency='0.012 0.018'
                numOctaves={2}
                seed={7}
                result='noise'
              />
              <feDisplacementMap
                in='SourceGraphic'
                in2='noise'
                scale={intensity}
                xChannelSelector='R'
                yChannelSelector='G'
              />
            </filter>
          </defs>
        </svg>
      )}
      <div
        aria-hidden='true'
        className='pointer-events-none absolute inset-0 opacity-50 transition-all duration-300'
        style={{
          background: toneGradient,
          filter: supportsSvg ? `url(#liquid-glass-${filterId})` : undefined
        }}
      />
      <div className='relative z-10'>{children}</div>
    </div>
  );
}

/**
 * SpecularButton -- tactile glass CTA with pointer specular highlight.
 * Renders as <span> inside <Link> by default, or as a native <button> when asButton is true.
 */
export function SpecularButton({
  children,
  className,
  variant = 'primary',
  href,
  asButton = false,
  type = 'button',
  disabled = false,
  onClick
}: {
  children: React.ReactNode;
  className?: string;
  variant?: 'primary' | 'secondary';
  href?: string;
  asButton?: boolean;
  type?: 'button' | 'submit' | 'reset';
  disabled?: boolean;
  onClick?: () => void;
}) {
  const [pos, setPos] = useState({ x: 50, y: 50, active: false });

  function handleMove(e: React.MouseEvent<HTMLElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    setPos({
      x: ((e.clientX - rect.left) / rect.width) * 100,
      y: ((e.clientY - rect.top) / rect.height) * 100,
      active: true
    });
  }

  const classes = cn(
    'group relative inline-flex min-h-[44px] cursor-pointer items-center justify-center gap-2 overflow-hidden rounded-full px-6 py-2.5 text-sm font-medium transition-all duration-200 select-none disabled:cursor-not-allowed disabled:opacity-55',
    variant === 'primary'
      ? 'border border-amber-200/35 bg-amber-300/[0.14] text-amber-50 shadow-[inset_0_1px_0_rgba(255,255,255,0.28)] backdrop-blur-md hover:border-amber-200/60 hover:bg-amber-300/[0.22]'
      : 'border border-white/15 bg-white/[0.04] text-zinc-100 shadow-[inset_0_1px_0_rgba(255,255,255,0.14)] backdrop-blur-md hover:border-amber-200/35 hover:bg-white/[0.08]',
    className
  );

  const inner = (
    <>
      <span
        aria-hidden='true'
        className='pointer-events-none absolute inset-0 transition-opacity duration-200'
        style={{
          opacity: pos.active ? 1 : 0,
          background: `radial-gradient(120px circle at ${pos.x}% ${pos.y}%, rgba(253,230,138,0.28), transparent 65%)`
        }}
      />
      <span className='relative z-10 inline-flex items-center gap-2'>{children}</span>
    </>
  );

  const focusRing =
    'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-200/70 focus-visible:ring-offset-2 focus-visible:ring-offset-[#07090D]';

  if (href) {
    return (
      <Link
        href={href}
        onClick={onClick}
        onMouseMove={handleMove}
        onMouseLeave={() => setPos((p) => ({ ...p, active: false }))}
        className={cn(classes, focusRing)}
      >
        {inner}
      </Link>
    );
  }

  if (asButton) {
    return (
      <button
        type={type}
        disabled={disabled}
        onClick={onClick}
        onMouseMove={handleMove}
        onMouseLeave={() => setPos((p) => ({ ...p, active: false }))}
        className={cn(classes, focusRing)}
      >
        {inner}
      </button>
    );
  }

  return (
    <span
      onMouseMove={handleMove}
      onMouseLeave={() => setPos((p) => ({ ...p, active: false }))}
      className={classes}
    >
      {inner}
    </span>
  );
}

export function ReflectiveCard({
  children,
  className
}: {
  children: React.ReactNode;
  className?: string;
}) {
  const [spot, setSpot] = useState({ x: 30, y: 20, active: false });

  return (
    <div
      onMouseMove={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        setSpot({
          x: ((e.clientX - r.left) / r.width) * 100,
          y: ((e.clientY - r.top) / r.height) * 100,
          active: true
        });
      }}
      onMouseLeave={() => setSpot((s) => ({ ...s, active: false }))}
      className={cn(
        'relative overflow-hidden rounded-2xl border border-white/[0.09] bg-[#0B0F14]/80 p-5 shadow-[0_14px_40px_rgba(0,0,0,0.55),inset_0_1px_0_rgba(255,255,255,0.12)] backdrop-blur-xl transition-colors duration-300 hover:border-white/[0.16]',
        className
      )}
    >
      <div
        aria-hidden='true'
        className='pointer-events-none absolute inset-0 transition-opacity duration-300'
        style={{
          opacity: spot.active ? 0.85 : 0.3,
          background: `radial-gradient(300px circle at ${spot.x}% ${spot.y}%, rgba(253,230,138,0.11), rgba(16,185,129,0.06) 42%, transparent 72%)`
        }}
      />
      <div className='relative z-10'>{children}</div>
    </div>
  );
}

export function GlassIconTile({
  icon,
  accent = 'emerald'
}: {
  icon: React.ReactNode;
  accent?: 'emerald' | 'amber' | 'rose';
}) {
  const accentBg =
    accent === 'amber'
      ? 'from-amber-300/70 to-amber-500/70'
      : accent === 'rose'
        ? 'from-rose-500/70 to-rose-700/70'
        : 'from-emerald-400/70 to-emerald-600/70';

  return (
    <div className='group/icon relative h-10 w-10 [perspective:600px]'>
      <span
        aria-hidden='true'
        className={cn(
          'absolute inset-0 rotate-[8deg] rounded-xl bg-gradient-to-br opacity-80 shadow-md transition-transform duration-300 group-hover/icon:rotate-[14deg]',
          accentBg
        )}
      />
      <span className='relative flex h-full w-full items-center justify-center rounded-xl border border-white/20 bg-white/[0.09] text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.3)] backdrop-blur-md'>
        {icon}
      </span>
    </div>
  );
}

export function SpotlightCard({
  children,
  className,
  spotlightColor = 'rgba(253, 230, 138, 0.11)'
}: {
  children: React.ReactNode;
  className?: string;
  spotlightColor?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState({ x: 0, y: 0, opacity: 0 });

  return (
    <div
      ref={ref}
      onMouseMove={(e) => {
        if (!ref.current) return;
        const rect = ref.current.getBoundingClientRect();
        setPos({ x: e.clientX - rect.left, y: e.clientY - rect.top, opacity: 1 });
      }}
      onMouseLeave={() => setPos((p) => ({ ...p, opacity: 0 }))}
      className={cn(
        'relative overflow-hidden rounded-2xl border border-white/[0.07] bg-[#0B0F14]/75 p-6 backdrop-blur-xl transition-colors duration-300 hover:border-white/[0.15]',
        className
      )}
    >
      <div
        aria-hidden='true'
        className='pointer-events-none absolute inset-0 transition-opacity duration-300'
        style={{
          opacity: pos.opacity,
          background: `radial-gradient(280px circle at ${pos.x}px ${pos.y}px, ${spotlightColor}, transparent 75%)`
        }}
      />
      <div className='relative z-10'>{children}</div>
    </div>
  );
}

export function BorderGlow({
  children,
  className,
  tone = 'neutral'
}: {
  children: React.ReactNode;
  className?: string;
  tone?: 'neutral' | 'emerald' | 'rose';
}) {
  const [pos, setPos] = useState({ x: 50, y: 0, active: false });
  const idleGradient =
    tone === 'rose'
      ? 'linear-gradient(135deg, rgba(244,63,94,0.45), rgba(255,255,255,0.07) 48%, rgba(245,158,11,0.22))'
      : tone === 'emerald'
        ? 'linear-gradient(135deg, rgba(16,185,129,0.45), rgba(255,255,255,0.07) 48%, rgba(253,230,138,0.22))'
        : 'linear-gradient(135deg, rgba(253,230,138,0.28), rgba(255,255,255,0.07) 48%, rgba(16,185,129,0.25))';

  return (
    <div
      onMouseMove={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        setPos({
          x: ((e.clientX - r.left) / r.width) * 100,
          y: ((e.clientY - r.top) / r.height) * 100,
          active: true
        });
      }}
      onMouseLeave={() => setPos((p) => ({ ...p, active: false }))}
      className={cn('relative rounded-[22px] p-[1px] transition-all duration-300', className)}
      style={{
        background: pos.active
          ? `radial-gradient(420px circle at ${pos.x}% ${pos.y}%, rgba(253,230,138,0.55), rgba(16,185,129,0.3) 40%, rgba(255,255,255,0.06) 72%)`
          : idleGradient
      }}
    >
      <div className='relative h-full w-full overflow-hidden rounded-[21px] bg-[#090D12]/95'>
        {children}
      </div>
    </div>
  );
}
