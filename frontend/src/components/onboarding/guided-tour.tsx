'use client';

import { useEffect, useState } from 'react';
import { IconArrowLeft, IconArrowRight, IconSparkles, IconX } from '@tabler/icons-react';
import { useOptionalI18n } from '@/components/i18n/locale-provider';
import { Button } from '@/components/ui/button';
import { useGuidedTour } from './tour-context';

interface SpotlightRect {
  top: number;
  left: number;
  width: number;
  height: number;
}

const PADDING = 8;

export function GuidedTourOverlay() {
  const { t } = useOptionalI18n();
  const { active, currentStep, stepIndex, steps, nextStep, prevStep, skipTour } = useGuidedTour();
  const [rect, setRect] = useState<SpotlightRect | null>(null);

  useEffect(() => {
    if (!active || !currentStep) return;

    let rafId = 0;
    let resizeObs: ResizeObserver | null = null;
    let mutObs: MutationObserver | null = null;
    let scrolledToId: string | null = null;

    const measure = () => {
      const el = document.querySelector(`[data-tour="${currentStep.target}"]`) as HTMLElement | null;
      if (!el) {
        setRect(null);
        return;
      }
      if (scrolledToId !== currentStep.id) {
        scrolledToId = currentStep.id;
        el.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' });
      }
      const box = el.getBoundingClientRect();
      if (box.width === 0 && box.height === 0) {
        setRect(null);
        return;
      }
      setRect({
        top: Math.max(4, box.top - PADDING),
        left: Math.max(4, box.left - PADDING),
        width: box.width + PADDING * 2,
        height: box.height + PADDING * 2
      });

      if (!resizeObs && typeof ResizeObserver !== 'undefined') {
        resizeObs = new ResizeObserver(() => {
          cancelAnimationFrame(rafId);
          rafId = requestAnimationFrame(measure);
        });
        resizeObs.observe(el);
      }
    };

    rafId = requestAnimationFrame(measure);
    const pollTimer = window.setInterval(measure, 180);
    window.addEventListener('resize', measure);
    window.addEventListener('scroll', measure, true);

    if (typeof MutationObserver !== 'undefined') {
      mutObs = new MutationObserver(() => {
        cancelAnimationFrame(rafId);
        rafId = requestAnimationFrame(measure);
      });
      mutObs.observe(document.body, { childList: true, subtree: true });
    }

    return () => {
      cancelAnimationFrame(rafId);
      window.clearInterval(pollTimer);
      window.removeEventListener('resize', measure);
      window.removeEventListener('scroll', measure, true);
      resizeObs?.disconnect();
      mutObs?.disconnect();
    };
  }, [active, currentStep]);

  useEffect(() => {
    if (!active) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        skipTour();
      } else if (e.key === 'ArrowRight') {
        e.preventDefault();
        nextStep();
      } else if (e.key === 'ArrowLeft') {
        e.preventDefault();
        prevStep();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [active, nextStep, prevStep, skipTour]);

  if (!active || !currentStep) return null;

  const isLast = stepIndex === steps.length - 1;
  const vpWidth = typeof window !== 'undefined' ? window.innerWidth : 1280;
  const vpHeight = typeof window !== 'undefined' ? window.innerHeight : 800;
  const cardWidth = Math.min(360, vpWidth - 32);

  let cardTop = Math.max(16, vpHeight / 2 - 110);
  let cardLeft = Math.max(16, vpWidth / 2 - cardWidth / 2);
  let arrowSide: 'top' | 'bottom' | 'none' = 'none';

  if (rect) {
    const spaceBelow = vpHeight - (rect.top + rect.height);
    if (spaceBelow >= 210) {
      cardTop = rect.top + rect.height + 14;
      arrowSide = 'top';
    } else {
      cardTop = Math.max(16, rect.top - 210);
      arrowSide = 'bottom';
    }
    cardLeft = Math.min(
      Math.max(16, rect.left + rect.width / 2 - cardWidth / 2),
      vpWidth - cardWidth - 16
    );
  }

  const arrowLeft = rect
    ? Math.min(Math.max(20, rect.left + rect.width / 2 - cardLeft - 6), cardWidth - 32)
    : 24;

  return (
    <div
      className='fixed inset-0 z-[100]'
      role='dialog'
      aria-modal='true'
      aria-label={t('shell.tour.ariaLabel', { title: currentStep.title })}
    >
      <svg className='pointer-events-auto fixed inset-0 h-full w-full' aria-hidden='true'>
        <defs>
          <mask id='dsh-spotlight-mask'>
            <rect width='100%' height='100%' fill='white' />
            {rect && (
              <rect
                x={rect.left}
                y={rect.top}
                width={rect.width}
                height={rect.height}
                rx={12}
                ry={12}
                fill='black'
              />
            )}
          </mask>
        </defs>
        <rect
          width='100%'
          height='100%'
          fill='rgba(4, 6, 10, 0.72)'
          mask='url(#dsh-spotlight-mask)'
          onClick={skipTour}
        />
        {rect && (
          <rect
            x={rect.left}
            y={rect.top}
            width={rect.width}
            height={rect.height}
            rx={12}
            ry={12}
            fill='none'
            stroke='rgba(252, 211, 77, 0.85)'
            strokeWidth={2}
            className='pointer-events-none'
          />
        )}
      </svg>

      <div
        style={{ top: cardTop, left: cardLeft, width: cardWidth }}
        className='fixed z-[101] rounded-2xl border border-amber-300/30 bg-[#0B0E14]/95 p-4 text-zinc-100 shadow-2xl backdrop-blur-xl'
      >
        {arrowSide === 'top' && (
          <div
            style={{ left: arrowLeft }}
            className='absolute -top-1.5 h-3 w-3 rotate-45 border-t border-l border-amber-300/30 bg-[#0B0E14]'
            aria-hidden='true'
          />
        )}
        {arrowSide === 'bottom' && (
          <div
            style={{ left: arrowLeft }}
            className='absolute -bottom-1.5 h-3 w-3 rotate-45 border-r border-b border-amber-300/30 bg-[#0B0E14]'
            aria-hidden='true'
          />
        )}

        <div className='flex items-start justify-between gap-2'>
          <div className='flex items-center gap-2 font-mono text-[11px] text-amber-200/90 uppercase'>
            <IconSparkles className='h-3.5 w-3.5' />
            <span>
              {t('shell.tour.stepProgress', { current: stepIndex + 1, total: steps.length })}
            </span>
          </div>
          <button
            type='button'
            aria-label={t('shell.tour.skipAria')}
            onClick={skipTour}
            className='cursor-pointer rounded p-1 text-zinc-400 transition-colors hover:bg-white/[0.06] hover:text-zinc-100'
          >
            <IconX className='h-4 w-4' />
          </button>
        </div>

        <h3 className='mt-2 text-sm font-semibold tracking-tight text-zinc-50'>
          {currentStep.title}
        </h3>
        <p className='mt-1.5 text-xs leading-relaxed text-zinc-300'>
          {currentStep.description}
        </p>

        <div className='mt-4 flex items-center justify-between gap-2 border-t border-white/[0.08] pt-3'>
          <button
            type='button'
            onClick={skipTour}
            className='cursor-pointer text-xs text-zinc-400 transition-colors hover:text-zinc-200'
          >
            {t('shell.tour.skip')}
          </button>
          <div className='flex items-center gap-1.5'>
            {stepIndex > 0 && (
              <Button
                type='button'
                size='sm'
                variant='ghost'
                onClick={prevStep}
                className='h-7 px-2.5 text-xs text-zinc-300 hover:bg-white/[0.06] hover:text-zinc-100'
              >
                <IconArrowLeft className='mr-1 h-3.5 w-3.5' />
                <span>{t('shell.tour.back')}</span>
              </Button>
            )}
            <Button
              type='button'
              size='sm'
              onClick={nextStep}
              className='h-7 border border-amber-300/35 bg-amber-300/15 px-3 text-xs text-amber-100 hover:bg-amber-300/25'
            >
              <span>{isLast ? t('shell.tour.finish') : t('shell.tour.next')}</span>
              {!isLast && <IconArrowRight className='ml-1 h-3.5 w-3.5' />}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
