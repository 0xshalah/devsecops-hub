import type { miscEn } from './en.misc';

/**
 * Bahasa Indonesia, gaya +62 Mode: santai, langsung, istilah teknis tetap Inggris.
 * Aturan keras: tidak ada em dash. Pakai koma, titik, titik dua, atau "·".
 */
export const miscId: Record<keyof typeof miscEn, string> = {
  // ── Settings: notifiers panel ─────────────────────────────────────────────
  'misc.notifiers.title': 'Channel Notifikasi Outbound',
  'misc.notifiers.description':
    'Kirim alert real-time ke Slack (Block Kit), Discord (Embeds), dan WhatsApp (Meta Cloud / Fonnte), lengkap dengan proteksi SSRF dan dedup cooldown.',
  'misc.notifiers.loading': 'Lagi load channel...',
  'misc.notifiers.empty': 'Belum ada channel notifikasi yang di-setup.',
  'misc.notifiers.sendTest': 'Kirim Test Alert',
  'misc.notifiers.sending': 'Lagi kirim...',
  'misc.notifiers.badge.policyFail': 'Policy Gate FAIL',
  'misc.notifiers.badge.kev': 'KEV Terdeteksi',
  'misc.notifiers.badge.sla': 'SLA Breach',
  'misc.notifiers.lastSent': 'Terakhir dikirim: {time}',
  'misc.notifiers.addTitle': 'Tambah Channel Notifikasi',
  'misc.notifiers.addDescription':
    'URL webhook dan token dienkripsi pakai AES-256-GCM dan divalidasi terhadap SSRF.',
  'misc.notifiers.field.provider': 'Provider',
  'misc.notifiers.field.name': 'Nama Channel',
  'misc.notifiers.field.namePlaceholder': 'contoh: #appsec-alerts',
  'misc.notifiers.field.waMode': 'Mode WhatsApp',
  'misc.notifiers.field.targetPhone': 'Nomor HP / Grup Target',
  'misc.notifiers.field.gatewayUrl': 'URL API / Gateway (opsional)',
  'misc.notifiers.field.accessToken': 'Access Token',
  'misc.notifiers.field.phoneNumberId': 'Meta Phone Number ID',
  'misc.notifiers.field.webhookUrl': 'URL Webhook Masuk (HTTPS)',
  'misc.notifiers.routing.policyFail': 'Policy Gate FAIL',
  'misc.notifiers.routing.kev': 'KEV Terdeteksi',
  'misc.notifiers.routing.sla': 'SLA Breach',
  'misc.notifiers.add': 'Tambah Channel',
  'misc.notifiers.adding': 'Lagi nambahin...',
  'misc.notifiers.deleteAria': 'Hapus channel',
  'misc.notifiers.error.nameRequired': 'Nama channel wajib diisi',
  'misc.notifiers.error.add': 'Gagal nambahin channel notifikasi',
  'misc.notifiers.error.test': 'Test alert gagal',
  'misc.notifiers.error.testRequest': 'Gagal kirim test alert',
  'misc.notifiers.toast.added': 'Channel {provider} udah ditambah dan dienkripsi',
  'misc.notifiers.toast.deleted': 'Channel notifikasi udah dihapus',
  'misc.notifiers.toast.testDelivered': 'Test alert terkirim',

  // ── Data table: faceted filter ────────────────────────────────────────────
  'misc.faceted.selected': '{count} dipilih',
  'misc.faceted.empty': 'Nggak ada hasil.',
  'misc.faceted.clear': 'Hapus filter',
  'misc.faceted.ariaFilter': 'Filter {title}',

  // ── File uploader ─────────────────────────────────────────────────────────
  'misc.uploader.aria': 'Upload file',
  'misc.uploader.dropHere': 'Lepas file di sini',
  'misc.uploader.dropOrClick': 'Tarik dan lepas file di sini, atau klik buat pilih file',
  'misc.uploader.hint.multiple': 'Kamu bisa upload {count} file (maks {size} per file)',
  'misc.uploader.hint.multipleAny': 'Kamu bisa upload beberapa file (maks {size} per file)',
  'misc.uploader.hint.single': 'Kamu bisa upload satu file, maks {size}',
  'misc.uploader.remove': 'Hapus file',
  'misc.uploader.error.singleFile': 'Nggak bisa upload lebih dari 1 file sekaligus',
  'misc.uploader.error.maxFiles': 'Nggak bisa upload lebih dari {count} file',
  'misc.uploader.error.rejected': 'File {name} ditolak',
  'misc.uploader.toast.uploading': 'Lagi upload {count} file...',
  'misc.uploader.toast.uploaded': '{count} file ke-upload',
  'misc.uploader.toast.uploadFailed': 'Gagal upload {count} file',

  // ── 404 page ──────────────────────────────────────────────────────────────
  'misc.notFound.eyebrow': 'HTTP 404 · ROUTE NGGAK ADA',
  'misc.notFound.title': 'Route ini nggak ada',
  'misc.notFound.description':
    'Halaman yang kamu minta mungkin udah dipindah, dicabut, atau di luar scope tenant yang aktif.',
  'misc.notFound.footer.routing': 'ROUTING FAIL-CLOSED',
  'misc.notFound.signIn': 'Masuk',
  'misc.notFound.statusCode': 'STATUS CODE',
  'misc.notFound.returnHome': 'Balik ke Home',
  'misc.notFound.openConsole': 'Buka Console',

  // ── Global error page ─────────────────────────────────────────────────────
  'misc.globalError.title': 'Ada yang error',
  'misc.globalError.description': 'Error yang nggak ketahuan muncul. Coba lagi ya.',
  'misc.globalError.retry': 'Coba lagi'
};
