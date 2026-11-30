/**
 * Misc surfaces: settings notifier channels, data-table faceted filter,
 * file uploader, 404 page, global error page.
 * English source strings; id.misc.ts must cover exactly the same key set.
 */
export const miscEn = {
  // ── Settings: notifiers panel ─────────────────────────────────────────────
  'misc.notifiers.title': 'Outbound Notification Channels',
  'misc.notifiers.description':
    'Deliver real-time alerts to Slack (Block Kit), Discord (Embeds), and WhatsApp (Meta Cloud / Fonnte) with SSRF protection and cooldown deduplication.',
  'misc.notifiers.loading': 'Loading channels...',
  'misc.notifiers.empty': 'No notification channels configured yet.',
  'misc.notifiers.sendTest': 'Send Test Alert',
  'misc.notifiers.sending': 'Sending...',
  'misc.notifiers.badge.policyFail': 'Policy Gate FAIL',
  'misc.notifiers.badge.kev': 'KEV Detected',
  'misc.notifiers.badge.sla': 'SLA Breach',
  'misc.notifiers.lastSent': 'Last sent: {time}',
  'misc.notifiers.addTitle': 'Add Notification Channel',
  'misc.notifiers.addDescription':
    'Webhook URLs and tokens are encrypted with AES-256-GCM and validated against SSRF.',
  'misc.notifiers.field.provider': 'Provider',
  'misc.notifiers.field.name': 'Channel Name',
  'misc.notifiers.field.namePlaceholder': 'e.g. #appsec-alerts',
  'misc.notifiers.field.waMode': 'WhatsApp Mode',
  'misc.notifiers.field.targetPhone': 'Target Phone / Group',
  'misc.notifiers.field.gatewayUrl': 'API / Gateway URL (optional)',
  'misc.notifiers.field.accessToken': 'Access Token',
  'misc.notifiers.field.phoneNumberId': 'Meta Phone Number ID',
  'misc.notifiers.field.webhookUrl': 'Incoming Webhook URL (HTTPS)',
  'misc.notifiers.routing.policyFail': 'Policy Gate FAIL',
  'misc.notifiers.routing.kev': 'KEV Detected',
  'misc.notifiers.routing.sla': 'SLA Breach',
  'misc.notifiers.add': 'Add Channel',
  'misc.notifiers.adding': 'Adding...',
  'misc.notifiers.deleteAria': 'Delete channel',
  'misc.notifiers.error.nameRequired': 'Channel name is required',
  'misc.notifiers.error.add': 'Failed to add notification channel',
  'misc.notifiers.error.test': 'Test alert failed',
  'misc.notifiers.error.testRequest': 'Failed to send test alert',
  'misc.notifiers.toast.added': '{provider} channel added and encrypted',
  'misc.notifiers.toast.deleted': 'Notification channel deleted',
  'misc.notifiers.toast.testDelivered': 'Test alert delivered',

  // ── Data table: faceted filter ────────────────────────────────────────────
  'misc.faceted.selected': '{count} selected',
  'misc.faceted.empty': 'No results found.',
  'misc.faceted.clear': 'Clear filters',
  'misc.faceted.ariaFilter': '{title} filter',

  // ── File uploader ─────────────────────────────────────────────────────────
  'misc.uploader.aria': 'Upload files',
  'misc.uploader.dropHere': 'Drop the files here',
  'misc.uploader.dropOrClick': "Drag 'n' drop files here, or click to select files",
  'misc.uploader.hint.multiple': 'You can upload {count} files (up to {size} each)',
  'misc.uploader.hint.multipleAny': 'You can upload multiple files (up to {size} each)',
  'misc.uploader.hint.single': 'You can upload a file with {size}',
  'misc.uploader.remove': 'Remove file',
  'misc.uploader.error.singleFile': 'Cannot upload more than 1 file at a time',
  'misc.uploader.error.maxFiles': 'Cannot upload more than {count} files',
  'misc.uploader.error.rejected': 'File {name} was rejected',
  'misc.uploader.toast.uploading': 'Uploading {count} files...',
  'misc.uploader.toast.uploaded': '{count} files uploaded',
  'misc.uploader.toast.uploadFailed': 'Failed to upload {count} files',

  // ── 404 page ──────────────────────────────────────────────────────────────
  'misc.notFound.eyebrow': 'HTTP 404 · RESOURCE NOT FOUND',
  'misc.notFound.title': 'This route does not exist',
  'misc.notFound.description':
    'The page you requested may have been moved, revoked, or is outside your active tenant scope.',
  'misc.notFound.footer.routing': 'FAIL-CLOSED ROUTING',
  'misc.notFound.signIn': 'Sign In',
  'misc.notFound.statusCode': 'STATUS CODE',
  'misc.notFound.returnHome': 'Return Home',
  'misc.notFound.openConsole': 'Open Console',

  // ── Global error page ─────────────────────────────────────────────────────
  'misc.globalError.title': 'Something went wrong',
  'misc.globalError.description': 'An unexpected error occurred. Please try again.',
  'misc.globalError.retry': 'Try again'
} as const;
