'use client';

import { useEffect, useRef } from 'react';
import { IconX } from '@tabler/icons-react';
import { useI18n } from '@/components/i18n/locale-provider';
import { LocaleToggle } from '@/components/i18n/locale-toggle';

export function DocsMobileDrawer({
  open,
  onClose,
  triggerRef,
  children
}: {
  open: boolean;
  onClose: () => void;
  triggerRef: React.RefObject<HTMLButtonElement | null>;
  children: React.ReactNode;
}) {
  const { t } = useI18n();
  const drawerRef = useRef<HTMLDivElement | null>(null);
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    requestAnimationFrame(() => closeBtnRef.current?.focus());

    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
        requestAnimationFrame(() => triggerRef.current?.focus());
        return;
      }
      if (e.key === 'Tab' && drawerRef.current) {
        const focusables = drawerRef.current.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), input, [tabindex]:not([tabindex="-1"])'
        );
        if (focusables.length === 0) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    }

    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [open, onClose, triggerRef]);

  if (!open) return null;

  function handleCloseClick() {
    onClose();
    requestAnimationFrame(() => triggerRef.current?.focus());
  }

  return (
    <div className='fixed inset-0 z-50 flex lg:hidden' data-testid='docs-mobile-drawer-backdrop'>
      <button
        type='button'
        tabIndex={-1}
        aria-label={t('docs.nav.closeMenu')}
        onClick={handleCloseClick}
        className='fixed inset-0 bg-black/75 backdrop-blur-sm'
      />
      <div
        ref={drawerRef}
        role='dialog'
        aria-modal='true'
        aria-label={t('docs.nav.label')}
        data-testid='docs-mobile-drawer'
        className='relative z-10 flex h-full w-[min(86vw,320px)] flex-col border-r border-white/[0.08] bg-[#07090D] shadow-2xl'
      >
        <div className='flex items-center justify-between gap-2 border-b border-white/[0.08] px-4 py-3'>
          <span className='font-mono text-xs font-medium tracking-wider text-zinc-300 uppercase'>
            {t('docs.brand.docs')}
          </span>
          <div className='flex items-center gap-2'>
            <LocaleToggle
              variant='landing'
              className='h-8 min-w-[54px] justify-center rounded-lg px-2 text-xs'
            />
            <button
              ref={closeBtnRef}
              type='button'
              onClick={handleCloseClick}
              aria-label={t('docs.nav.closeMenu')}
              className='inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg border border-white/[0.1] bg-white/[0.03] text-zinc-200 focus-visible:ring-2 focus-visible:ring-amber-300/80 focus-visible:outline-none'
            >
              <IconX className='h-4 w-4' aria-hidden='true' />
            </button>
          </div>
        </div>
        <div className='flex-1 overflow-y-auto px-4 py-5'>{children}</div>
      </div>
    </div>
  );
}
