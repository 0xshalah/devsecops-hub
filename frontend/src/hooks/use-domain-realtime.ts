'use client';

import {
  useRealtimeEvents,
  type RealtimeEventEnvelope
} from '@/components/realtime/realtime-provider';

const FINDING_EVENTS = ['finding.created', 'finding.updated', 'finding.triaged'] as const;
const OVERVIEW_EVENTS = ['overview.changed', 'scan_run.completed', 'finding.triaged'] as const;
const SERVICE_EVENTS = [
  'service.created',
  'service.updated',
  'scan_run.completed',
  'finding.triaged'
] as const;
const BUILD_EVENTS = [
  'build.queued',
  'build.started',
  'build.stage',
  'build.completed',
  'build.stopped',
  'build.artifact'
] as const;

export function useFindingsRealtime(onEvent: (event: RealtimeEventEnvelope) => void) {
  useRealtimeEvents(FINDING_EVENTS, onEvent);
}

export function useOverviewRealtime(onEvent: (event: RealtimeEventEnvelope) => void) {
  useRealtimeEvents(OVERVIEW_EVENTS, onEvent);
}

export function useServicesRealtime(onEvent: (event: RealtimeEventEnvelope) => void) {
  useRealtimeEvents(SERVICE_EVENTS, onEvent);
}

export function useBuildRealtime(onEvent: (event: RealtimeEventEnvelope) => void) {
  useRealtimeEvents(BUILD_EVENTS, onEvent);
}
