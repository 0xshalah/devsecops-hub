'use client';

import React, { useEffect, useId, useRef, useState, useSyncExternalStore } from 'react';
import { motion, useInView, useReducedMotion } from 'motion/react';
import { cn } from '@/lib/utils';

const emptySubscribe = () => () => {};
function useIsHydrated() {
  return useSyncExternalStore(emptySubscribe, () => true, () => false);
}

/**
 * StabiloHighlight (adapted from codrops-repos/OnScrollTextHighlight .hx-6).
 * Sweeps a chisel-tip highlighter/stabilo band left-to-right behind the phrase
 * when entering the viewport, with subtle organic marker-edge texture.
 */
export function StabiloHighlight({
  children,
  tone = 'amber',
  className
}: {
  children: React.ReactNode;
  tone?: 'amber' | 'emerald';
  className?: string;
}) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.6 });
  const reduced = useReducedMotion();
  const mounted = useIsHydrated();
  const filterId = useId().replace(/:/g, '');

  const active = !mounted || reduced || inView;
  const markerBg =
    tone === 'emerald'
      ? 'bg-gradient-to-r from-emerald-400/90 via-emerald-300/90 to-emerald-400/85'
      : 'bg-gradient-to-r from-amber-300/95 via-amber-200/95 to-amber-400/90';

  return (
    <span
      ref={ref}
      className={cn(
        'relative inline-block whitespace-nowrap px-1.5 -mx-0.5',
        className
      )}
    >
      <svg className='pointer-events-none absolute h-0 w-0' aria-hidden='true'>
        <defs>
          <filter id={`stabilo-${filterId}`} x='-4%' y='-10%' width='108%' height='120%'>
            <feTurbulence type='fractalNoise' baseFrequency='0.04 0.35' numOctaves={2} seed={5} result='n' />
            <feDisplacementMap in='SourceGraphic' in2='n' scale={2.2} xChannelSelector='R' yChannelSelector='G' />
          </filter>
        </defs>
      </svg>
      <motion.span
        aria-hidden='true'
        initial={false}
        animate={{ scaleX: active ? 1 : 0, opacity: active ? 1 : 0 }}
        transition={{ duration: reduced ? 0 : 0.72, ease: [0.22, 1, 0.36, 1] }}
        style={{ filter: `url(#stabilo-${filterId})`, transformOrigin: 'left center' }}
        className={cn(
          'pointer-events-none absolute -inset-x-0.5 top-[12%] bottom-[4%] -z-0 -skew-x-6 rounded-[7px] shadow-[0_0_24px_rgba(245,158,11,0.18)]',
          markerBg
        )}
      />
      <span className='relative z-10 font-semibold text-[#07090D]'>
        {children}
      </span>
    </span>
  );
}

const GLYPHS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789:#.-';

/**
 * DecryptedText (adapted from React Bits DecryptedText).
 * Cryptographic reveal for compact technical labels without layout shift.
 */
export function DecryptedText({
  text,
  className
}: {
  text: string;
  className?: string;
}) {
  const reduced = useReducedMotion();
  const [display, setDisplay] = useState(text);

  useEffect(() => {
    if (reduced) {
      return;
    }
    let frame = 0;
    const totalFrames = text.length + 10;
    const timer = setInterval(() => {
      frame += 1;
      const revealed = Math.max(0, frame - 4);
      const next = text
        .split('')
        .map((ch, i) => {
          if (ch === ' ' || ch === '\u00B7' || i < revealed) return ch;
          return GLYPHS[(i + frame * 3) % GLYPHS.length];
        })
        .join('');
      setDisplay(next);
      if (frame >= totalFrames) {
        setDisplay(text);
        clearInterval(timer);
      }
    }, 28);
    return () => clearInterval(timer);
  }, [reduced, text]);

  const shown = reduced ? text : display;
  return (
    <span className={cn('font-mono tracking-wider tabular-nums', className)} aria-label={text}>
      {shown}
    </span>
  );
}

/**
 * CountUp (adapted from React Bits CountUp).
 * Renders target value on SSR for zero hydration mismatch & SEO, then animates on view.
 */
export function CountUp({
  to,
  prefix = '',
  suffix = '',
  durationMs = 850,
  className
}: {
  to: number;
  prefix?: string;
  suffix?: string;
  durationMs?: number;
  className?: string;
}) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.5 });
  const reduced = useReducedMotion();
  const [val, setVal] = useState(to);
  const hasAnimated = useRef(false);

  useEffect(() => {
    if (!inView || hasAnimated.current || reduced || to === 0) return;
    hasAnimated.current = true;
    const start = performance.now();
    let raf = 0;
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / durationMs);
      const eased = 1 - Math.pow(1 - t, 3);
      setVal(Math.round(to * eased));
      if (t < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [durationMs, inView, reduced, to]);

  return (
    <span ref={ref} className={cn('tabular-nums', className)}>
      {prefix}
      {val}
      {suffix}
    </span>
  );
}
