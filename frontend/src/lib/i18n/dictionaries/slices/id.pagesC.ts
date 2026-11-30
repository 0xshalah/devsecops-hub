import type { pagesCEn } from './en.pagesC';

/**
 * Bahasa Indonesia, gaya +62 Mode: santai, langsung, istilah teknis tetap Inggris.
 * Aturan keras: tidak ada em dash. Pakai koma, titik, titik dua, atau "·".
 */
export const pagesCId: Record<keyof typeof pagesCEn, string> = {
  // ── Shared ────────────────────────────────────────────────────────────────
  'pagesC.common.loadingPermissions': 'Memuat permission...',

  // ── Supply Chain & SBOM: header, tabs ─────────────────────────────────────
  'pagesC.supplyChain.title': 'Supply Chain & SBOM',
  'pagesC.supplyChain.description':
    'Cari CVE/paket lintas service, inventory CycloneDX & SPDX, plus verifikasi digest Cosign.',
  'pagesC.supplyChain.actions.uploadSbom': 'Upload SBOM',
  'pagesC.supplyChain.actions.recordAttestation': 'Catat Attestation',
  'pagesC.supplyChain.tabs.search': 'Cari CVE & Paket Lintas Service',
  'pagesC.supplyChain.tabs.inventory': 'Inventory SBOM ({count})',
  'pagesC.supplyChain.tabs.attestations': 'Attestation Cosign ({count})',

  // ── Supply Chain: cross-service search ────────────────────────────────────
  'pagesC.supplyChain.search.title': 'Cari di Semua Microservice',
  'pagesC.supplyChain.search.description':
    'Query pakai CVE ID, nama paket, atau PURL buat lacak service yang kena dan digest artifact-nya.',
  'pagesC.supplyChain.search.placeholder': 'CVE-2026-... atau pkg:npm/lodash',
  'pagesC.supplyChain.search.ecosystemAria': 'Filter berdasarkan ecosystem',
  'pagesC.supplyChain.search.allEcosystems': 'Semua Ecosystem',
  'pagesC.supplyChain.search.kevOnly': 'KEV Saja',
  'pagesC.supplyChain.search.searching': 'Mencari...',
  'pagesC.supplyChain.search.submit': 'Cari',
  'pagesC.supplyChain.search.empty': 'Nggak ada komponen SBOM atau korelasi CVE yang cocok.',
  'pagesC.supplyChain.table.service': 'Service',
  'pagesC.supplyChain.table.package': 'Paket / Komponen',
  'pagesC.supplyChain.table.ecosystemLicense': 'Ecosystem & Lisensi',
  'pagesC.supplyChain.table.artifactDigest': 'Digest Artifact',
  'pagesC.supplyChain.table.riskIntel': 'Intel Risiko',
  'pagesC.supplyChain.table.findings': 'Findings',
  'pagesC.supplyChain.table.licenseUnknown': 'Tidak diketahui',
  'pagesC.supplyChain.table.drillDown': 'Lihat detail',

  // ── Supply Chain: SBOM inventory tab ──────────────────────────────────────
  'pagesC.supplyChain.inventory.title': 'Dokumen SBOM yang Sudah Masuk',
  'pagesC.supplyChain.inventory.description':
    'Klik dokumen SBOM mana pun buat lihat komponen hasil parsing dan ekspresi lisensinya.',
  'pagesC.supplyChain.inventory.format': 'Format',
  'pagesC.supplyChain.inventory.tool': 'Tool Generator',
  'pagesC.supplyChain.inventory.components': 'Komponen',
  'pagesC.supplyChain.inventory.digest': 'Digest Artifact',
  'pagesC.supplyChain.inventory.ingested': 'Masuk',
  'pagesC.supplyChain.inventory.loading': 'Memuat inventory SBOM...',
  'pagesC.supplyChain.inventory.empty': 'Belum ada dokumen SBOM yang masuk.',

  // ── Supply Chain: Cosign attestations tab ─────────────────────────────────
  'pagesC.supplyChain.attestations.title': 'Viewer Digest Cosign & Sigstore',
  'pagesC.supplyChain.attestations.description':
    'Digest container immutable yang terikat ke identitas signer Fulcio, issuer OIDC, dan transparency log Rekor.',
  'pagesC.supplyChain.attestations.kpi.verified': 'Digest Terverifikasi',
  'pagesC.supplyChain.attestations.kpi.failed': 'Verifikasi Gagal',
  'pagesC.supplyChain.attestations.kpi.unverified': 'Unsigned / Belum Diverifikasi',
  'pagesC.supplyChain.attestations.loading': 'Memuat attestation Cosign...',
  'pagesC.supplyChain.attestations.empty': 'Belum ada attestation Cosign yang tercatat.',
  'pagesC.supplyChain.attestations.status.verified': 'Terverifikasi',
  'pagesC.supplyChain.attestations.status.failed': 'Gagal',
  'pagesC.supplyChain.attestations.signer': 'Signer:',
  'pagesC.supplyChain.attestations.oidcIssuer': 'OIDC Issuer:',
  'pagesC.supplyChain.attestations.badgeProvenance': 'SLSA Provenance',
  'pagesC.supplyChain.attestations.badgeSbomAttestation': 'SBOM Attestation',

  // ── Supply Chain: upload SBOM dialog ──────────────────────────────────────
  'pagesC.supplyChain.upload.title': 'Upload SBOM (CycloneDX / SPDX)',
  'pagesC.supplyChain.upload.description':
    'Upload file JSON CycloneDX 1.4-1.7 atau SPDX 2.3 (maks 18 MB) buat index komponennya.',
  'pagesC.supplyChain.upload.digestLabel': 'Digest Artifact (opsional)',
  'pagesC.supplyChain.upload.fileLabel': 'File JSON SBOM',
  'pagesC.supplyChain.upload.uploading': 'Mengunggah...',
  'pagesC.supplyChain.upload.submit': 'Ingest SBOM',
  'pagesC.supplyChain.form.service': 'Service',
  'pagesC.supplyChain.form.servicePlaceholder': 'ID atau nama service',

  // ── Supply Chain: record attestation dialog ───────────────────────────────
  'pagesC.supplyChain.attestationDialog.title': 'Catat Attestation Cosign',
  'pagesC.supplyChain.attestationDialog.description':
    'Daftarkan digest image container yang immutable plus record verifikasi Sigstore.',
  'pagesC.supplyChain.attestationDialog.statusLabel': 'Status Verifikasi',
  'pagesC.supplyChain.attestationDialog.statusVerified': 'Terverifikasi',
  'pagesC.supplyChain.attestationDialog.statusFailed': 'Gagal',
  'pagesC.supplyChain.attestationDialog.statusUnverified': 'Belum Diverifikasi',
  'pagesC.supplyChain.attestationDialog.statusUnsigned': 'Tanpa Signature',
  'pagesC.supplyChain.attestationDialog.imageRef': 'Image Reference',
  'pagesC.supplyChain.attestationDialog.imageDigest': 'Digest Image (sha256:...)',
  'pagesC.supplyChain.attestationDialog.digestPlaceholder': 'sha256:<64 karakter hex>',
  'pagesC.supplyChain.attestationDialog.signerIdentity': 'Identitas Signer',
  'pagesC.supplyChain.attestationDialog.rekorIndex': 'Index Log Rekor (opsional)',
  'pagesC.supplyChain.attestationDialog.oidcIssuer': 'OIDC Issuer',
  'pagesC.supplyChain.attestationDialog.recording': 'Menyimpan...',

  // ── Supply Chain: SBOM detail sheet ──────────────────────────────────────
  'pagesC.supplyChain.sheet.loading': 'Memuat SBOM...',
  'pagesC.supplyChain.sheet.summary': '{count} komponen · Digest: {digest}',
  'pagesC.supplyChain.sheet.fetching': 'Mengambil daftar komponen...',

  // ── Supply Chain: copy labels + toasts ───────────────────────────────────
  'pagesC.supplyChain.copy.digest': 'digest',
  'pagesC.supplyChain.copy.artifactDigest': 'artifact digest',
  'pagesC.supplyChain.copy.imageDigest': 'image digest',
  'pagesC.supplyChain.toast.copied': '{label} tersalin',
  'pagesC.supplyChain.toast.fileTooLarge': 'File SBOM lewat batas upload 18 MB.',
  'pagesC.supplyChain.toast.digestInvalid': 'Format digest harus sha256:<64 karakter hex>.',
  'pagesC.supplyChain.toast.invalidJson': 'File yang dipilih bukan JSON valid.',
  'pagesC.supplyChain.toast.invalidFormat':
    'SBOM harus CycloneDX (bomFormat: CycloneDX) atau SPDX 2.x (spdxVersion: SPDX-2.*).',
  'pagesC.supplyChain.toast.ingestFailed': 'Gagal ingest SBOM.',
  'pagesC.supplyChain.toast.ingestSuccess': 'SBOM berhasil di-ingest ({count} komponen terindeks).',
  'pagesC.supplyChain.toast.imageDigestInvalid':
    'Digest image harus persis sesuai format sha256:<64 karakter hex>.',
  'pagesC.supplyChain.toast.rekorInvalid': 'Index log Rekor harus bilangan bulat nggak negatif.',
  'pagesC.supplyChain.toast.recordFailed': 'Gagal mencatat attestation.',
  'pagesC.supplyChain.toast.recordSuccess': 'Attestation Cosign tercatat.',

  // ── Policy Gates ─────────────────────────────────────────────────────────
  'pagesC.policyGates.title': 'Policy Gates',
  'pagesC.policyGates.description':
    'Aturan rilis CI/CD fail-closed yang dievaluasi tiap scan SARIF dan attestation supply chain.',
  'pagesC.policyGates.readOnly': 'Read-Only',
  'pagesC.policyGates.actions.create': 'Policy Gate Baru',
  'pagesC.policyGates.form.titleEdit': 'Edit Policy Gate',
  'pagesC.policyGates.form.titleCreate': 'Bikin Policy Gate',
  'pagesC.policyGates.form.description':
    'Set threshold enforcement fail-closed buat pipeline workspace kamu.',
  'pagesC.policyGates.form.name': 'Nama Gate',
  'pagesC.policyGates.form.namePlaceholder': 'Gate Fail-Closed Produksi',
  'pagesC.policyGates.form.epssThreshold': 'Threshold Risiko EPSS (0.05 - 0.99)',
  'pagesC.policyGates.form.severityThreshold': 'Threshold Severity',
  'pagesC.policyGates.form.severityCritical': 'Critical saja',
  'pagesC.policyGates.form.severityHigh': 'High & Critical',
  'pagesC.policyGates.form.severityMedium': 'Medium ke atas',
  'pagesC.policyGates.form.failClosed': 'Mode Fail-Closed',
  'pagesC.policyGates.form.blockKev': 'Blokir CISA KEV Aktif',
  'pagesC.policyGates.form.blockSecrets': 'Blokir Secret Hardcoded',
  'pagesC.policyGates.form.saving': 'Menyimpan...',
  'pagesC.policyGates.form.saveChanges': 'Simpan Perubahan',
  'pagesC.policyGates.form.submitCreate': 'Bikin Policy Gate',
  'pagesC.policyGates.loading': 'Memuat policy gate...',
  'pagesC.policyGates.empty.title': 'Belum ada policy gate yang disetel.',
  'pagesC.policyGates.empty.body':
    'Bikin policy gate fail-closed buat blokir exploit KEV, secret, dan risiko EPSS tinggi.',
  'pagesC.policyGates.card.unnamed': 'Gate Tanpa Nama',
  'pagesC.policyGates.card.active': 'Aktif',
  'pagesC.policyGates.card.disabled': 'Nonaktif',
  'pagesC.policyGates.card.failClosed': 'Fail-Closed',
  'pagesC.policyGates.card.warnOnly': 'Warn-Only',
  'pagesC.policyGates.card.editAria': 'Edit policy',
  'pagesC.policyGates.card.confirmDelete': 'Konfirmasi',
  'pagesC.policyGates.card.deleteAria': 'Hapus policy',
  'pagesC.policyGates.card.epssThreshold': 'Threshold EPSS:',
  'pagesC.policyGates.card.severity': 'Severity:',
  'pagesC.policyGates.card.kev': 'CISA KEV:',
  'pagesC.policyGates.card.secrets': 'Secrets:',
  'pagesC.policyGates.card.enabled': 'Aktif',
  'pagesC.policyGates.error.load': 'Gagal memuat policy gate.',
  'pagesC.policyGates.error.save': 'Gagal menyimpan policy gate.',
  'pagesC.policyGates.error.toggle': 'Gagal mengubah setting policy.',
  'pagesC.policyGates.error.delete': 'Gagal menghapus policy gate.',
  'pagesC.policyGates.notice.created': 'Policy gate dibuat.',
  'pagesC.policyGates.notice.updated': 'Policy gate di-update.',
  'pagesC.policyGates.notice.deleted': 'Policy gate dihapus.',
  'pagesC.policyGates.notice.toggled': 'Policy "{name}" di-update.',

  // ── Evidence Reports ─────────────────────────────────────────────────────
  'pagesC.evidence.title': 'Laporan Bukti Audit',
  'pagesC.evidence.description':
    'Bikin paket compliance Markdown atau PDF dengan verifikasi SHA-256 buat auditor dan leadership.',
  'pagesC.evidence.form.title': 'Bikin Paket Bukti',
  'pagesC.evidence.form.description':
    'Pilih format output, rentang waktu laporan, dan scope service kalau perlu.',
  'pagesC.evidence.form.format': 'Format',
  'pagesC.evidence.form.formatPdf': 'Laporan PDF (.pdf)',
  'pagesC.evidence.form.formatMarkdown': 'Markdown (.md)',
  'pagesC.evidence.form.window': 'Rentang',
  'pagesC.evidence.form.window7d': '7 hari terakhir',
  'pagesC.evidence.form.window30d': '30 hari terakhir',
  'pagesC.evidence.form.window90d': '90 hari terakhir',
  'pagesC.evidence.form.serviceScope': 'Scope Service',
  'pagesC.evidence.form.allServices': 'Semua Service',
  'pagesC.evidence.action.generate': 'Unduh Bukti {format}',
  'pagesC.evidence.action.generating': 'Membuat Paket...',
  'pagesC.evidence.error.export': 'Gagal bikin paket bukti.',
  'pagesC.evidence.result.complete': 'Ekspor selesai: {filename}',
  'pagesC.evidence.result.copySha': 'Salin SHA-256',
  'pagesC.evidence.included.title': 'Isi Tiap Paket',
  'pagesC.evidence.included.executive.title': '1. Postur Eksekutif & Kecepatan Remediasi',
  'pagesC.evidence.included.executive.body':
    'Findings terbuka, jumlah KEV, metrik SLA lewat batas, dan Gate Pass Rate.',
  'pagesC.evidence.included.owasp.title': '2. Findings OWASP / CWE & Risk Acceptance',
  'pagesC.evidence.included.owasp.body':
    'Daftar risiko yang sudah diprioritaskan plus exception yang disetujui dan tanggal kedaluwarsanya.',
  'pagesC.evidence.included.supplyChain.title': '3. SBOM & Digest Cosign Supply Chain',
  'pagesC.evidence.included.supplyChain.body':
    'Digest image sha256 yang dipin, jumlah CycloneDX/SPDX, dan verifikasi Sigstore.',
  'pagesC.evidence.included.audit.title': '4. Audit Trail Immutable & Checksum',
  'pagesC.evidence.included.audit.body':
    'Event export dicatat di audit_logs lengkap dengan header SHA-256 kriptografis.',
  'pagesC.evidence.recent.title': 'Ekspor Bukti Terbaru',
  'pagesC.evidence.recent.description': 'Riwayat audit log paket compliance yang sudah dibuat.',
  'pagesC.evidence.recent.empty': 'Belum ada export bukti yang tercatat di audit log terbaru.',
  'pagesC.evidence.recent.loading': 'Memuat riwayat ekspor...',
  'pagesC.evidence.recent.window': 'rentang: {window}',
  'pagesC.evidence.recent.actorFallback': 'user',

  // ── Evidence export menu (shared component) ───────────────────────────────
  'pagesC.exportMenu.trigger': 'Ekspor Bukti',
  'pagesC.exportMenu.exporting': 'Mengekspor...',
  'pagesC.exportMenu.downloadMarkdown': 'Unduh Markdown (.md)',
  'pagesC.exportMenu.downloadPdf': 'Unduh PDF (.pdf)',
  'pagesC.exportMenu.toast.exported': 'Bukti berhasil diekspor ({filename})',
  'pagesC.exportMenu.toast.exportedSha': 'Bukti berhasil diekspor ({filename}) · SHA-256: {sha}...',
  'pagesC.exportMenu.toast.failed': 'Ekspor bukti gagal (HTTP {status})'
};
