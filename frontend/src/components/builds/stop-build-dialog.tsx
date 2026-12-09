'use client';

import { useState } from 'react';
import { toast } from 'sonner';
import { useI18n } from '@/components/i18n/locale-provider';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { apiFetch } from '@/lib/auth-client';

interface StopBuildDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  buildId: string;
  buildStatus: string;
  onStopped: () => void;
}

export function StopBuildDialog({
  open,
  onOpenChange,
  buildId,
  buildStatus,
  onStopped
}: StopBuildDialogProps) {
  const { t } = useI18n();
  const [reason, setReason] = useState('');
  const [stopping, setStopping] = useState(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  async function handleConfirm() {
    setStopping(true);
    setErrMsg(null);
    try {
      const res = await apiFetch(`/api/v1/ci/builds/${encodeURIComponent(buildId)}/stop`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          reason: reason.trim() || t('builds.stop.reasonPlaceholder')
        })
      });
      const body = (await res.json().catch(() => ({}))) as { detail?: string };
      if (!res.ok) {
        const msg = body.detail || t('builds.stop.failed');
        setErrMsg(msg);
        toast.error(msg);
        setStopping(false);
        return;
      }
      toast.success(t('builds.stop.success'));
      setStopping(false);
      onOpenChange(false);
      onStopped();
    } catch {
      setErrMsg(t('builds.stop.failed'));
      toast.error(t('builds.stop.failed'));
      setStopping(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('builds.stop.confirmTitle')}</DialogTitle>
          <DialogDescription>
            {buildStatus === 'queued'
              ? t('builds.stop.confirmQueued')
              : t('builds.stop.confirmRunning')}
          </DialogDescription>
        </DialogHeader>
        <div className='space-y-2'>
          <Label htmlFor='stop-reason'>{t('builds.stop.reasonLabel')}</Label>
          <Input
            id='stop-reason'
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder={t('builds.stop.reasonPlaceholder')}
          />
          {errMsg && (
            <p role='alert' className='text-sm text-rose-400'>
              {errMsg}
            </p>
          )}
        </div>
        <DialogFooter>
          <Button type='button' variant='destructive' onClick={handleConfirm} disabled={stopping}>
            {stopping ? t('builds.stop.stopping') : t('builds.stop.confirmAction')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
