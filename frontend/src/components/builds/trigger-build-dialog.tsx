'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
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

interface ServiceOption {
  id: string;
  name: string;
}

interface TriggerBuildDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  services: ServiceOption[];
  canOperateConnectors: boolean;
  defaultServiceId?: string;
}

export function TriggerBuildDialog({
  open,
  onOpenChange,
  services,
  canOperateConnectors,
  defaultServiceId = ''
}: TriggerBuildDialogProps) {
  const { t } = useI18n();
  const router = useRouter();
  const [serviceId, setServiceId] = useState(defaultServiceId);
  const [jobName, setJobName] = useState('');
  const [branch, setBranch] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  async function handleSubmit(e: React.SyntheticEvent<HTMLFormElement>) {
    e.preventDefault();
    setSubmitting(true);
    setErrMsg(null);
    try {
      const payload: Record<string, unknown> = { strategy: 'auto' };
      if (serviceId) payload.service_id = serviceId;
      if (canOperateConnectors && jobName.trim()) payload.job_name = jobName.trim();
      if (branch.trim()) payload.parameters = { BRANCH: branch.trim() };

      const res = await apiFetch('/api/v1/ci/trigger', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const body = (await res.json().catch(() => ({}))) as {
        build_id?: string;
        detail?: string;
        error?: string;
      };
      if (!res.ok) {
        const msg = body.detail || body.error || t('builds.triggerFailed');
        setErrMsg(msg);
        toast.error(msg);
        setSubmitting(false);
        return;
      }

      toast.success(t('builds.triggerSuccess'));
      onOpenChange(false);
      setSubmitting(false);
      if (body.build_id) {
        router.push(`/dashboard/builds/${body.build_id}`);
      } else {
        router.refresh();
      }
    } catch {
      setErrMsg(t('builds.triggerFailed'));
      toast.error(t('builds.triggerFailed'));
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('builds.triggerTitle')}</DialogTitle>
          <DialogDescription>{t('builds.triggerDescription')}</DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className='space-y-4'>
          <div className='space-y-1.5'>
            <Label htmlFor='trigger-service'>{t('builds.serviceLabel')}</Label>
            <select
              id='trigger-service'
              value={serviceId}
              onChange={(e) => setServiceId(e.target.value)}
              className='border-input bg-background flex h-9 w-full rounded-md border px-3 text-sm'
            >
              <option value=''>{t('builds.serviceAny')}</option>
              {services.map((svc) => (
                <option key={svc.id} value={svc.id}>
                  {svc.name}
                </option>
              ))}
            </select>
          </div>
          {canOperateConnectors && (
            <div className='space-y-1.5'>
              <Label htmlFor='trigger-job'>{t('builds.jobLabel')}</Label>
              <Input
                id='trigger-job'
                value={jobName}
                onChange={(e) => setJobName(e.target.value)}
                placeholder={t('builds.jobPlaceholder')}
              />
            </div>
          )}
          <div className='space-y-1.5'>
            <Label htmlFor='trigger-branch'>{t('builds.branchLabel')}</Label>
            <Input
              id='trigger-branch'
              value={branch}
              onChange={(e) => setBranch(e.target.value)}
              placeholder={t('builds.branchPlaceholder')}
            />
          </div>
          {errMsg && (
            <p role='alert' className='text-sm text-rose-400'>
              {errMsg}
            </p>
          )}
          <DialogFooter>
            <Button type='submit' disabled={submitting}>
              {submitting ? t('builds.triggering') : t('builds.trigger')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
