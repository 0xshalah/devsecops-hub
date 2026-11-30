'use client';

import {
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from 'recharts';
import { useI18n } from '@/components/i18n/locale-provider';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';

export interface BurndownPoint {
  week_start: string;
  new_findings: number;
  resolved_findings: number;
  net_open_backlog: number;
}

export interface AgeBucketRow {
  bucket: string;
  label: string;
  critical: number;
  high: number;
  medium: number;
  low: number;
  risk_accepted: number;
}

export function OverviewCharts({
  burndown,
  ageChartRows,
  showRiskAccepted,
  onToggleRiskAccepted,
  onDrillBucket
}: {
  burndown: BurndownPoint[];
  ageChartRows: AgeBucketRow[];
  showRiskAccepted: boolean;
  onToggleRiskAccepted: (checked: boolean) => void;
  onDrillBucket: (bucket: string, severity?: string) => void;
}) {
  const { t } = useI18n();
  return (
    <div className='grid gap-4 lg:grid-cols-2'>
      <Card>
        <CardHeader>
          <CardTitle className='text-base'>{t('pagesA.charts.burndown.title')}</CardTitle>
          <CardDescription>{t('pagesA.charts.burndown.description')}</CardDescription>
        </CardHeader>
        <CardContent className='h-72'>
          <ResponsiveContainer width='100%' height='100%'>
            <ComposedChart data={burndown}>
              <CartesianGrid strokeDasharray='3 3' opacity={0.2} />
              <XAxis dataKey='week_start' tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend />
              <Bar dataKey='new_findings' name={t('pagesA.charts.burndown.seriesNew')} fill='#ef4444' radius={[3, 3, 0, 0]} />
              <Bar dataKey='resolved_findings' name={t('pagesA.charts.burndown.seriesResolved')} fill='#22c55e' radius={[3, 3, 0, 0]} />
              <Line type='monotone' dataKey='net_open_backlog' name={t('pagesA.charts.burndown.seriesBacklog')} stroke='#3b82f6' strokeWidth={2} />
            </ComposedChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className='flex flex-row items-start justify-between gap-2'>
          <div>
            <CardTitle className='text-base'>{t('pagesA.charts.age.title')}</CardTitle>
            <CardDescription>{t('pagesA.charts.age.description')}</CardDescription>
          </div>
          <div className='flex items-center gap-2'>
            <Switch id='toggle-ra' checked={showRiskAccepted} onCheckedChange={onToggleRiskAccepted} />
            <Label htmlFor='toggle-ra' className='text-xs'>{t('pagesA.charts.age.riskAccepted')}</Label>
          </div>
        </CardHeader>
        <CardContent className='h-72'>
          <ResponsiveContainer width='100%' height='100%'>
            <BarChart data={ageChartRows}>
              <CartesianGrid strokeDasharray='3 3' opacity={0.2} />
              <XAxis dataKey='label' tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend />
              <Bar
                dataKey='critical'
                stackId='a'
                name='Critical'
                fill='#dc2626'
                className='cursor-pointer'
                onClick={(e) => {
                  const b = (e?.payload as { bucket?: string } | undefined)?.bucket;
                  if (b) onDrillBucket(String(b), 'critical');
                }}
              />
              <Bar
                dataKey='high'
                stackId='a'
                name='High'
                fill='#f97316'
                className='cursor-pointer'
                onClick={(e) => {
                  const b = (e?.payload as { bucket?: string } | undefined)?.bucket;
                  if (b) onDrillBucket(String(b), 'high');
                }}
              />
              <Bar
                dataKey='medium'
                stackId='a'
                name='Medium'
                fill='#eab308'
                className='cursor-pointer'
                onClick={(e) => {
                  const b = (e?.payload as { bucket?: string } | undefined)?.bucket;
                  if (b) onDrillBucket(String(b), 'medium');
                }}
              />
              <Bar
                dataKey='low'
                stackId='a'
                name='Low'
                fill='#64748b'
                className='cursor-pointer'
                onClick={(e) => {
                  const b = (e?.payload as { bucket?: string } | undefined)?.bucket;
                  if (b) onDrillBucket(String(b), 'low');
                }}
              />
              {showRiskAccepted && (
                <Bar
                  dataKey='risk_accepted'
                  stackId='a'
                  name={t('pagesA.charts.age.riskAccepted')}
                  fill='#8b5cf6'
                  className='cursor-pointer'
                  onClick={(e) => {
                    const b = (e?.payload as { bucket?: string } | undefined)?.bucket;
                    if (b) onDrillBucket(String(b), 'risk_accepted');
                  }}
                />
              )}
            </BarChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>
    </div>
  );
}
