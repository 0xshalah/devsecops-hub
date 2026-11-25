'use client';

import { useRef } from 'react';
import { motion, useInView, useReducedMotion } from 'motion/react';
import { cn } from '@/lib/utils';

/**
 * Subtle film/paper grain overlay (opacity 0.025) so #07090D obsidian
 * surfaces feel tactile without hurting readability or GPU budgets.
 */
export function ObsidianGrainOverlay({ className }: { className?: string }) {
  return (
    <div
      aria-hidden='true'
      className={cn(
        'pointer-events-none fixed inset-0 z-10 opacity-[0.025] mix-blend-overlay',
        className
      )}
      style={{
        backgroundImage:
          "url(\"data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E\")",
        backgroundRepeat: 'repeat',
        backgroundSize: '180px 180px'
      }}
    />
  );
}

/**
 * Restraint-first architectural dot grid.
 * Low opacity (0.22) with radial mask so typography stays razor-sharp.
 */
export function DotGridBackground({ className }: { className?: string }) {
  return (
    <div
      aria-hidden='true'
      className={cn(
        'pointer-events-none absolute inset-0 overflow-hidden opacity-[0.22]',
        className
      )}
      style={{
        backgroundImage:
          'radial-gradient(circle, rgba(226, 232, 240, 0.24) 1px, transparent 1px)',
        backgroundSize: '36px 36px',
        maskImage:
          'radial-gradient(ellipse 75% 65% at 50% 30%, #000 18%, transparent 82%)',
        WebkitMaskImage:
          'radial-gradient(ellipse 75% 65% at 50% 30%, #000 18%, transparent 82%)'
      }}
    />
  );
}

/**
 * Architectural concentric radar sweep.
 * Pauses automatically when scrolled out of viewport or when
 * prefers-reduced-motion is enabled.
 */
export function RadarBackground({
  className,
  subtle = false
}: {
  className?: string;
  subtle?: boolean;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const inView = useInView(containerRef, { amount: 0.05 });
  const reduced = useReducedMotion();
  const shouldAnimate = inView && !reduced;

  const ringBorder = subtle
    ? 'border-white/[0.035]'
    : 'border-white/[0.055]';

  return (
    <div
      ref={containerRef}
      aria-hidden='true'
      className={cn(
        'pointer-events-none absolute inset-0 overflow-hidden',
        className
      )}
    >
      {/* Concentric hairline rings */}
      {[280, 480, 680, 900].map((size) => (
        <div
          key={size}
          style={{ width: size, height: size }}
          className={cn(
            'absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 rounded-full border',
            ringBorder
          )}
        />
      ))}

      {/* Crosshair hairlines */}
      <div className='absolute top-1/2 left-0 h-px w-full bg-gradient-to-r from-transparent via-white/[0.04] to-transparent' />
      <div className='absolute top-0 left-1/2 h-full w-px bg-gradient-to-b from-transparent via-white/[0.04] to-transparent' />

      {/* Slow conic sweep paused off-screen */}
      <motion.div
        initial={false}
        animate={shouldAnimate ? { rotate: 360 } : { rotate: 0 }}
        transition={
          shouldAnimate
            ? { duration: 24, repeat: Infinity, ease: 'linear' }
            : { duration: 0 }
        }
        className={cn(
          'absolute top-1/2 left-1/2 h-[840px] w-[840px] -translate-x-1/2 -translate-y-1/2 rounded-full',
          subtle ? 'opacity-30' : 'opacity-45'
        )}
        style={{
          background:
            'conic-gradient(from 0deg, transparent 0deg, rgba(251, 191, 36, 0.09) 28deg, transparent 62deg)'
        }}
      />

      {/* Subtle obsidian vignette */}
      <div
        className='absolute inset-0'
        style={{
          background:
            'radial-gradient(circle at 50% 50%, transparent 18%, #07090D 76%)'
        }}
      />
    </div>
  );
}

/**
 * Infinite horizontal security-standard marquee.
 * Uses IntersectionObserver to pause off-screen and respects reduced motion.
 */
export function LogoLoop({
  items,
  className
}: {
  items: string[];
  className?: string;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const inView = useInView(containerRef, { amount: 0.05 });
  const reduced = useReducedMotion();
  const shouldAnimate = inView && !reduced;
  const duplicated = [...items, ...items];

  return (
    <div
      ref={containerRef}
      className={cn(
        'relative overflow-hidden border-y border-white/[0.06] bg-white/[0.015] py-4',
        className
      )}
      style={{
        maskImage:
          'linear-gradient(to right, transparent, #000 10%, #000 90%, transparent)',
        WebkitMaskImage:
          'linear-gradient(to right, transparent, #000 10%, #000 90%, transparent)'
      }}
    >
      <motion.div
        initial={false}
        animate={shouldAnimate ? { x: ['0%', '-50%'] } : { x: '0%' }}
        transition={
          shouldAnimate
            ? { duration: 36, repeat: Infinity, ease: 'linear' }
            : { duration: 0 }
        }
        className='flex w-max items-center gap-10 pr-10'
      >
        {duplicated.map((item, idx) => (
          <div
            key={`${item}-${idx}`}
            className='flex items-center gap-3 font-mono text-xs tracking-[0.14em] text-slate-400 uppercase'
          >
            <span className='h-1 w-1 rounded-full bg-amber-300/60' />
            <span className='whitespace-nowrap'>{item}</span>
          </div>
        ))}
      </motion.div>
    </div>
  );
}
