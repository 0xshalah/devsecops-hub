import type { pagesAEn } from './en.pagesA';

/**
 * Bahasa Indonesia, gaya +62 Mode: santai, langsung, istilah teknis tetap Inggris.
 * Aturan keras: tidak ada em dash. Pakai koma, titik, titik dua, atau "·".
 */
export const pagesAId: Record<keyof typeof pagesAEn, string> = {
  // Findings: header
  'pagesA.findings.title': 'Findings Keamanan',
  'pagesA.findings.subtitle': 'Diurutkan pakai RBVM Composite Risk Score · {count} findings cocok',
  'pagesA.findings.lastSynced': 'Terakhir sync {time}',
  'pagesA.findings.realtime.live': 'Live',
  'pagesA.findings.realtime.reconnecting': 'Menyambung ulang',
  'pagesA.findings.actions.reconnect': 'Sambung Ulang',
  'pagesA.findings.actions.refresh': 'Muat Ulang',

  // Findings: quick filters
  'pagesA.findings.chip.allOpen': 'Semua Open',
  'pagesA.findings.chip.kev': 'KEV Aktif',
  'pagesA.findings.chip.highEpss': 'EPSS >= 0.5',
  'pagesA.findings.chip.slaOverdue': 'SLA Lewat',
  'pagesA.findings.chip.riskAccepted': 'Risk Accepted',
  'pagesA.findings.search.placeholder': 'Cari CVE, rule ID, file, atau service...',
  'pagesA.findings.actions.filter': 'Filter',
  'pagesA.findings.drillDown': 'Filter drill-down:',
  'pagesA.findings.drill.age': 'Age: {value}',
  'pagesA.findings.drill.severity': 'Severity: {value}',
  'pagesA.findings.drill.service': 'Service: {value}',

  // Findings: table
  'pagesA.findings.columns.riskScore': 'Risk Score',
  'pagesA.findings.columns.finding': 'Finding / CVE & Rule ID',
  'pagesA.findings.columns.service': 'Service & File',
  'pagesA.findings.columns.signals': 'Sinyal Ancaman',
  'pagesA.findings.columns.status': 'Status & SLA',
  'pagesA.findings.loading': 'Memuat findings...',
  'pagesA.findings.empty': 'Nggak ada findings yang cocok sama filter ini.',
  'pagesA.findings.loadPermissions': 'Memuat permission...',
  'pagesA.findings.triage.failed': 'Update triage gagal',

  // Findings: SLA helper
  'pagesA.findings.sla.resolved': 'Resolved',
  'pagesA.findings.sla.falsePositive': 'False Positive',
  'pagesA.findings.sla.acceptedUntil': 'Diterima sampai {date}',
  'pagesA.findings.sla.riskAccepted': 'Risk Accepted',
  'pagesA.findings.sla.none': 'Tanpa SLA',
  'pagesA.findings.sla.overdue': 'Lewat {days}d',
  'pagesA.findings.sla.left': 'Sisa {days}d',

  // Finding drawer
  'pagesA.drawer.slaOverdue': 'SLA Lewat',
  'pagesA.drawer.section.evidence': 'Evidence & RBVM Risk Breakdown',
  'pagesA.drawer.score': 'Skor {score} / 100',
  'pagesA.drawer.rbvm.cvss': 'CVSS ({score})',
  'pagesA.drawer.rbvm.epss': 'FIRST EPSS ({pct}%)',
  'pagesA.drawer.rbvm.kev': 'CISA KEV ({state})',
  'pagesA.drawer.rbvm.assetExposure': 'Exposure Aset ({value})',
  'pagesA.drawer.kev.active': 'Aktif',
  'pagesA.drawer.kev.inactive': 'Tidak',
  'pagesA.drawer.remediation': 'Panduan Remediasi',
  'pagesA.drawer.triage.title': 'Aksi Triage',
  'pagesA.drawer.triage.readOnly': 'Read-Only',
  'pagesA.drawer.triage.readOnlyHint': 'Role kamu cuma bisa baca findings.',
  'pagesA.drawer.status.inProgress': 'In Progress',
  'pagesA.drawer.status.resolved': 'Resolved',
  'pagesA.drawer.status.falsePositive': 'False Positive',
  'pagesA.drawer.status.acceptRisk': 'Terima Risiko',
  'pagesA.drawer.status.reopen': 'Buka Lagi',
  'pagesA.drawer.triage.reasonLabel': 'Alasan',
  'pagesA.drawer.triage.required': '(wajib)',
  'pagesA.drawer.triage.optional': '(opsional)',
  'pagesA.drawer.triage.reasonPlaceholder': 'Tulis alasan buat audit trail...',
  'pagesA.drawer.triage.expiresLabel': 'Berlaku Sampai (maks {days} hari)',
  'pagesA.drawer.triage.submit': 'Terapkan Keputusan Triage',
  'pagesA.drawer.triage.updating': 'Menyimpan...',
  'pagesA.drawer.error.reasonRequired': 'Alasan wajib diisi buat False Positive atau Risk Accepted.',
  'pagesA.drawer.error.expiryRequired': 'Tanggal berlaku wajib diisi kalau mau terima risiko.',
  'pagesA.drawer.error.updateFailed': 'Gagal update status triage',
  'pagesA.drawer.audit.title': 'Aktivitas & Audit Trail',
  'pagesA.drawer.audit.empty': 'Belum ada transisi triage yang tercatat.',

  // Overview: header
  'pagesA.overview.title': 'Ringkasan Keamanan',
  'pagesA.overview.subtitle':
    'Pantau risiko keamanan yang sudah diprioritaskan, kecepatan remediasi, kesehatan release gate, dan backlog open.',
  'pagesA.overview.realtime.live': 'Live',
  'pagesA.overview.realtime.reconnecting': 'Menyambung ulang',
  'pagesA.overview.filter.serviceAria': 'Filter berdasarkan service',
  'pagesA.overview.filter.allServices': 'Semua Service',
  'pagesA.overview.actions.refresh': 'Muat Ulang Data',
  'pagesA.overview.actions.loading': 'Memuat...',

  // Overview: KPI cards
  'pagesA.overview.kpi.exploited.title': 'Risiko Exploit & Masih Open',
  'pagesA.overview.kpi.exploited.hintLabel': 'Definisi exploited dan open risks',
  'pagesA.overview.kpi.exploited.hintText':
    'Lacak isu keamanan open, termasuk CISA Known Exploited Vulnerabilities (KEV).',
  'pagesA.overview.kpi.exploited.footer': '{open} total open · {accepted} risk accepted',
  'pagesA.overview.kpi.exploited.cta': 'Klik buat lihat KEV open',
  'pagesA.overview.kpi.mttr.title': 'Mean Time to Fix (Critical)',
  'pagesA.overview.kpi.mttr.hintLabel': 'Definisi Mean Time to Fix',
  'pagesA.overview.kpi.mttr.hintText':
    'Rata-rata hari dari deteksi pertama sampai fix terverifikasi, dibanding target SLA kamu.',
  'pagesA.overview.kpi.mttr.withinSla': 'Masuk SLA',
  'pagesA.overview.kpi.mttr.breached': 'Lewat SLA',
  'pagesA.overview.kpi.mttr.footer': 'P50 {p50}d · P90 {p90}d (target <={target}d)',
  'pagesA.overview.kpi.mttr.footerEmpty': 'Tidak termasuk exception yang di-dismiss & di-approve',
  'pagesA.overview.kpi.mttr.tooltip': 'Median (P50): {p50}d | P90: {p90}d | Target: <={target}d',
  'pagesA.overview.kpi.mttr.tooltipEmpty': 'Belum ada findings resolved di window ini',
  'pagesA.overview.kpi.gate.title': 'Pass Rate Release Gate',
  'pagesA.overview.kpi.gate.footer': '{runs} runs dalam window {window}',
  'pagesA.overview.kpi.gate.cta': 'Klik buat lihat scan runs',
  'pagesA.overview.kpi.overdue.title': 'Isu Lewat SLA',
  'pagesA.overview.kpi.overdue.footer': '{count} exception kedaluwarsa dalam 7 hari',
  'pagesA.overview.kpi.overdue.cta': 'Klik buat triage yang lewat',

  // Overview: service + gate lists
  'pagesA.overview.services.title': 'Service Paling Berisiko',
  'pagesA.overview.services.description': 'Diurutkan dari risiko exploit aktif dan priority score.',
  'pagesA.overview.services.openFindings': '{count} findings open',
  'pagesA.overview.services.kevBadge': '{count} KEV',
  'pagesA.overview.services.maxBadge': 'Maks {score}',
  'pagesA.overview.gateRuns.title': 'Verdict Release Gate Terbaru',
  'pagesA.overview.gateRuns.description': 'Evaluasi pipeline CI terakhir di semua service yang dipantau.',

  // Overview: charts
  'pagesA.charts.burndown.title': 'Burn-down Vulnerability (Mingguan)',
  'pagesA.charts.burndown.description': 'Findings baru vs resolved plus backlog open bersih.',
  'pagesA.charts.burndown.seriesNew': 'Baru',
  'pagesA.charts.burndown.seriesResolved': 'Resolved',
  'pagesA.charts.burndown.seriesBacklog': 'Backlog Open',
  'pagesA.charts.age.title': 'Age Bucket Backlog Open',
  'pagesA.charts.age.description': 'Klik segmen bar mana pun buat drill-down ke Findings.',
  'pagesA.charts.age.riskAccepted': 'Risk Accepted',

  // Overview: error boundary
  'pagesA.overview.error.message': 'Gagal memuat statistik: {message}',
  'pagesA.overview.error.retrying': 'Mencoba lagi...',
  'pagesA.overview.error.tryAgain': 'Coba Lagi',
  'pagesA.overview.error.retryingAria': 'Mencoba lagi'
};
