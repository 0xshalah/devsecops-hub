'use client';

import { useState } from 'react';
import { IconDownload, IconFileCode, IconFileTypePdf } from '@tabler/icons-react';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger
} from '@/components/ui/dropdown-menu';
import { useOptionalI18n } from '@/components/i18n/locale-provider';
import { apiFetch } from '@/lib/auth-client';
import type { Translator } from '@/lib/i18n/config';
import { usePermissions } from '@/lib/permissions';

export async function downloadEvidenceReport(
  format: 'markdown' | 'pdf',
  options?: { windowKey?: string; serviceId?: string; t?: Translator }
): Promise<void> {
  const tr = options?.t;
  const params = new URLSearchParams({
    format,
    window: options?.windowKey || '30d'
  });
  if (options?.serviceId) {
    params.set('service_id', options.serviceId);
  }
  const res = await apiFetch(`/api/v1/evidence/export?${params.toString()}`);
  if (!res.ok) {
    const text = await res.text().catch(() => '');
    const fallback = tr
      ? tr('pagesC.exportMenu.toast.failed', { status: res.status })
      : `Evidence export failed (HTTP ${res.status})`;
    toast.error(text || fallback);
    return;
  }
  const blob = await res.blob();
  const cd = res.headers.get('content-disposition') || '';
  const match = cd.match(/filename="?([^";]+)"?/i);
  const ext = format === 'pdf' ? 'pdf' : 'md';
  const filename = match?.[1] || `devsecops-evidence.${ext}`;
  const sha256 = res.headers.get('x-evidence-sha256') || '';

  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);

  const shaShort = sha256.slice(0, 12);
  const successMessage = sha256
    ? tr
      ? tr('pagesC.exportMenu.toast.exportedSha', { filename, sha: shaShort })
      : `Evidence exported (${filename}) · SHA-256: ${shaShort}...`
    : tr
      ? tr('pagesC.exportMenu.toast.exported', { filename })
      : `Evidence exported (${filename})`;

  toast.success(successMessage);
}

export function EvidenceExportMenu({
  windowKey = '30d',
  serviceId
}: {
  windowKey?: string;
  serviceId?: string;
}) {
  const { can } = usePermissions();
  const { t } = useOptionalI18n();
  const [busy, setBusy] = useState(false);

  if (!can('evidence:export')) {
    return null;
  }

  async function handleDownload(format: 'markdown' | 'pdf') {
    setBusy(true);
    try {
      await downloadEvidenceReport(format, { windowKey, serviceId, t });
    } finally {
      setBusy(false);
    }
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={
          <Button size='sm' variant='outline' disabled={busy}>
            <IconDownload className='mr-1.5 h-3.5 w-3.5' />
            {busy ? t('pagesC.exportMenu.exporting') : t('pagesC.exportMenu.trigger')}
          </Button>
        }
      />
      <DropdownMenuContent align='end'>
        <DropdownMenuItem onClick={() => void handleDownload('markdown')}>
          <IconFileCode className='mr-2 h-4 w-4' />
          {t('pagesC.exportMenu.downloadMarkdown')}
        </DropdownMenuItem>
        <DropdownMenuItem onClick={() => void handleDownload('pdf')}>
          <IconFileTypePdf className='mr-2 h-4 w-4' />
          {t('pagesC.exportMenu.downloadPdf')}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
