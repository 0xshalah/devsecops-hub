import type { shellEn } from './en.shell';

/**
 * Bahasa Indonesia, gaya +62 Mode: santai, langsung, istilah teknis tetap Inggris.
 * Aturan keras: tidak ada em dash. Pakai koma, titik, titik dua, atau "·".
 */
export const shellId: Record<keyof typeof shellEn, string> = {
  // ── Command palette trigger ───────────────────────────────────────────────
  'shell.search.placeholder': 'Cari...',
  'shell.search.aria': 'Cari',

  // ── Guided tour overlay ───────────────────────────────────────────────────
  'shell.tour.ariaLabel': 'Tur terpandu: {title}',
  'shell.tour.stepProgress': 'Langkah {current} dari {total}',
  'shell.tour.skipAria': 'Lewati tur',
  'shell.tour.skip': 'Lewati',
  'shell.tour.back': 'Kembali',
  'shell.tour.next': 'Lanjut',
  'shell.tour.finish': 'Selesai',

  // ── Guided tour steps: owner / appsec ─────────────────────────────────────
  'shell.tour.owner.workspace.title': 'Workspace & Isolasi Tenant',
  'shell.tour.owner.workspace.desc':
    'Pindah antar environment yang terisolasi atau bikin workspace baru kapan aja. Tiap workspace punya service, policy, dan audit trail sendiri.',
  'shell.tour.owner.posture.title': 'Postur Keamanan yang Diprioritaskan',
  'shell.tour.owner.posture.desc':
    'Pantau risiko yang aktif dieksploitasi (KEV), kecepatan fix critical, pass rate release gate, dan backlog yang telat dalam satu view eksekutif.',
  'shell.tour.owner.services.title': 'Service & Exposure Tier',
  'shell.tour.owner.services.desc':
    'Daftarkan microservice dan set exposure tier (internet-facing vs internal) biar risk scoring membobot blast radius yang sebenarnya secara akurat.',
  'shell.tour.owner.scanRuns.title': 'Scan Run & Upload SARIF',
  'shell.tour.owner.scanRuns.desc':
    'Cek run security otomatis dari CI atau upload laporan SARIF 2.1.0 langsung buat evaluasi findings terhadap policy workspace kamu.',
  'shell.tour.owner.gates.title': 'Policy Gate Fail-Closed',
  'shell.tour.owner.gates.desc':
    'Tentukan aturan release yang otomatis blokir deployment begitu ada CVE yang aktif dieksploitasi, secret bocor, atau issue EPSS tinggi.',
  'shell.tour.owner.alerts.title': 'AI Coding Agent & Alert Real-Time',
  'shell.tour.owner.alerts.desc':
    'Terbitkan token MCP dengan scope terbatas buat Cursor, Claude Code, atau Codex, dan pantau alert keamanan real-time di topbar.',

  // ── Guided tour steps: developer ──────────────────────────────────────────
  'shell.tour.dev.posture.title': 'Postur Keamanan yang Diprioritaskan',
  'shell.tour.dev.posture.desc':
    'Fokus ke vulnerability berdampak besar dulu, bukan ke jumlah temuan scanner yang berisik.',
  'shell.tour.dev.findings.title': 'Triage & Fix Findings',
  'shell.tour.dev.findings.desc':
    'Cek lokasi kode dan hint remediasi, lalu pindahin issue ke In Progress atau Resolved sambil kamu kirim fix.',
  'shell.tour.dev.scanRuns.title': 'Scan Run & Upload Manual',
  'shell.tour.dev.scanRuns.desc':
    'Cek putusan gate dari pipeline atau upload laporan SARIF lokal sebelum buka pull request.',
  'shell.tour.dev.alerts.title': 'Alert Real-Time & Docs',
  'shell.tour.dev.alerts.desc':
    'Dapat alert langsung begitu release gate blokir branch kamu, dan buka Dokumentasi kapan aja dari menu ?.',

  // ── Guided tour steps: auditor ────────────────────────────────────────────
  'shell.tour.auditor.posture.title': 'Postur Keamanan Eksekutif',
  'shell.tour.auditor.posture.desc':
    'Review kecepatan remediasi, exception yang aktif, dan compliance release gate di seluruh workspace.',
  'shell.tour.auditor.evidence.title': 'Export Laporan Compliance',
  'shell.tour.auditor.evidence.desc':
    'Generate paket audit Markdown atau PDF terverifikasi SHA-256 yang mencakup postur, exception, dan bukti supply chain.',
  'shell.tour.auditor.audit.title': 'Audit Trail Immutable',
  'shell.tour.auditor.audit.desc':
    'Cek catatan append-only dari tiap keputusan triage, perubahan policy, dan approval risk acceptance.',
  'shell.tour.auditor.supplyChain.title': 'Verifikasi SBOM & Cosign',
  'shell.tour.auditor.supplyChain.desc':
    'Verifikasi SBOM CycloneDX/SPDX dan signature kriptografis image container.',

  // ── Getting started checklist ─────────────────────────────────────────────
  'shell.checklist.title': 'Checklist Awal',
  'shell.checklist.progress': '{completed} dari {total} selesai ({pct}%)',
  'shell.checklist.takeTour': 'Ikut Tur Terpandu',
  'shell.checklist.expand': 'Buka checklist',
  'shell.checklist.collapse': 'Tutup checklist',
  'shell.checklist.hide': 'Sembunyikan',
  'shell.checklist.banner':
    'Baru di sini? Ikut walkthrough interaktif 60 detik yang disesuaikan sama role kamu.',
  'shell.checklist.startTour': 'Mulai Tur Terpandu',
  'shell.checklist.dismiss': 'Tutup',
  'shell.checklist.completed': 'Selesai',

  // ── Checklist steps ───────────────────────────────────────────────────────
  'shell.checklist.step.service.title': 'Daftarkan service pertama kamu',
  'shell.checklist.step.service.desc':
    'Definisikan aplikasi atau microservice dan set exposure tier-nya.',
  'shell.checklist.step.service.cta': 'Tambah service',
  'shell.checklist.step.scan.title': 'Jalankan atau upload scan keamanan pertama',
  'shell.checklist.step.scan.desc': 'Upload laporan SARIF 2.1.0 atau trigger scan dari pipeline.',
  'shell.checklist.step.scan.cta': 'Buka scan',
  'shell.checklist.step.gate.title': 'Cek Policy Gate buat release kamu',
  'shell.checklist.step.gate.desc':
    'Pastikan threshold fail-closed buat vulnerability yang aktif dieksploitasi.',
  'shell.checklist.step.gate.cta': 'Cek gate',
  'shell.checklist.step.integration.title': 'Sambungkan pipeline CI atau AI coding agent',
  'shell.checklist.step.integration.desc':
    'Hubungkan GitHub Actions, Jenkins, atau terbitkan token MCP dengan scope terbatas buat IDE kamu.',
  'shell.checklist.step.integration.cta': 'Sambungkan',
  'shell.checklist.step.evidence.title': 'Export laporan compliance atau undang teammate',
  'shell.checklist.step.evidence.desc':
    'Bagikan evidence keamanan terverifikasi SHA-256 atau kolaborasi sama tim.',
  'shell.checklist.step.evidence.cta.export': 'Export laporan',
  'shell.checklist.step.evidence.cta.team': 'Setelan tim',

  // ── Data table ────────────────────────────────────────────────────────────
  'shell.table.empty': 'Nggak ada hasil.',
  'shell.pagination.selected': '{count} {unit} dipilih',
  'shell.pagination.unit.row': 'baris',
  'shell.pagination.unit.rows': 'baris',
  'shell.pagination.notShown': '({count} nggak ditampilkan)',
  'shell.pagination.rowsPerPage': 'Baris per halaman',
  'shell.pagination.page': 'Halaman {page} dari {count}',
  'shell.pagination.first': 'Ke halaman pertama',
  'shell.pagination.prev': 'Ke halaman sebelumnya',
  'shell.pagination.next': 'Ke halaman berikutnya',
  'shell.pagination.last': 'Ke halaman terakhir',

  // ── Date filter ───────────────────────────────────────────────────────────
  'shell.dateFilter.placeholder': 'Pilih tanggal',
  'shell.dateFilter.rangePlaceholder': 'Pilih rentang tanggal',
  'shell.dateFilter.popoverAria': 'Filter {title}',
  'shell.dateFilter.clearAria': 'Hapus filter {title}',
  'shell.dateFilter.clear': 'Hapus',

  // ── Toolbar ───────────────────────────────────────────────────────────────
  'shell.toolbar.reset': 'Reset',
  'shell.toolbar.resetAria': 'Reset filter',

  // ── Column visibility ─────────────────────────────────────────────────────
  'shell.viewOptions.trigger': 'Kolom',
  'shell.viewOptions.triggerAria': 'Atur kolom',
  'shell.viewOptions.contentAria': 'Kolom',
  'shell.viewOptions.searchPlaceholder': 'Cari kolom...',
  'shell.viewOptions.empty': 'Nggak ada kolom.',

  // ── Column header menu ────────────────────────────────────────────────────
  'shell.columnHeader.asc': 'Asc',
  'shell.columnHeader.desc': 'Desc',
  'shell.columnHeader.hide': 'Sembunyikan'
};
