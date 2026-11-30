import type { landingExtrasEn } from './en.landingExtras';

/**
 * Bahasa Indonesia, gaya +62 Mode: santai, langsung, istilah teknis tetap Inggris.
 * Aturan keras: tidak ada em dash. Pakai koma, titik, titik dua, atau "·".
 */
export const landingExtrasId: Record<keyof typeof landingExtrasEn, string> = {
  // ── Shared ───────────────────────────────────────────────────────────────
  'landingExtras.separator': '·',

  // ── Sandbox: kontrol policy gate ─────────────────────────────────────────
  'landingExtras.sandbox.controls.title': 'Kontrol Policy Gate',
  'landingExtras.sandbox.controls.eval': 'evaluasi client 0ms',
  'landingExtras.sandbox.preset.label': 'Preset Skenario Release',
  'landingExtras.sandbox.preset.active': 'AKTIF',
  'landingExtras.sandbox.preset.load': 'PAKAI',
  'landingExtras.sandbox.preset.zeroDay.label': 'Exploit KEV Zero-Day',
  'landingExtras.sandbox.preset.zeroDay.short': 'KEV Zero-Day',
  'landingExtras.sandbox.preset.clean.label': 'Release Produksi (Bersih)',
  'landingExtras.sandbox.preset.clean.short': 'Produksi Bersih',
  'landingExtras.sandbox.preset.unsigned.label': 'Image Drift Tanpa Signature',
  'landingExtras.sandbox.preset.unsigned.short': 'Drift Tanpa Sig',
  'landingExtras.sandbox.threshold.label': 'Threshold Risiko EPSS',
  'landingExtras.sandbox.threshold.min': '0.10 (Ketat)',
  'landingExtras.sandbox.threshold.mid': '0.50',
  'landingExtras.sandbox.threshold.max': '0.95 (Longgar)',
  'landingExtras.sandbox.toggle.kev.label': 'Blokir CISA KEV Aktif',
  'landingExtras.sandbox.toggle.kev.hint': 'Stop release kalau ada CVE yang udah dieksploitasi',
  'landingExtras.sandbox.toggle.cosign.label': 'Wajib Digest Cosign Terverifikasi',
  'landingExtras.sandbox.toggle.cosign.hint':
    'Tolak image tanpa signature atau tag :latest yang mutable',
  'landingExtras.sandbox.toggle.secrets.label': 'Blokir Secret Hardcoded',
  'landingExtras.sandbox.toggle.secrets.hint': 'Gate gagal kalau ada token live masuk ke diff',

  // ── Sandbox: evaluasi live ───────────────────────────────────────────────
  'landingExtras.sandbox.verdict.live': 'EVALUASI LIVE',
  'landingExtras.sandbox.verdict.fail': 'FAIL · DEPLOY DIBLOKIR',
  'landingExtras.sandbox.verdict.pass': 'PASS · DIGEST DISETUJUI',
  'landingExtras.sandbox.tabs.aria': 'Tab inspeksi control plane',
  'landingExtras.sandbox.tabs.gate': 'Policy Gate',
  'landingExtras.sandbox.tabs.sbom': 'SBOM & Digest Cosign',
  'landingExtras.sandbox.tabs.mcp': 'Tool Call Agent MCP',
  'landingExtras.sandbox.finding.rbvm': 'Skor RBVM',
  'landingExtras.sandbox.finding.block': 'BLOCK',
  'landingExtras.sandbox.finding.allow': 'ALLOW',
  'landingExtras.sandbox.finding.note.kevActive': 'Eksploitasi aktif, masuk CISA KEV',
  'landingExtras.sandbox.finding.note.backdoor': 'Signature backdoor di layer container',
  'landingExtras.sandbox.finding.note.upgraded': 'Udah di-upgrade lewat range semver yang kena',
  'landingExtras.sandbox.finding.note.rebuilt': 'Rebuild dari digest distroless yang di-pin',
  'landingExtras.sandbox.finding.note.lockfile': 'Dependency udah di-update di lockfile',
  'landingExtras.sandbox.finding.note.baseLayerEpss':
    'Base layer lewat threshold EPSS yang ketat',
  'landingExtras.sandbox.cosign.title': 'Status Cosign Sigstore Bundle',
  'landingExtras.sandbox.cosign.verified': 'VERIFIED',
  'landingExtras.sandbox.cosign.missing': 'ATTESTATION HILANG',
  'landingExtras.sandbox.cosign.note.unsigned': 'Bundle Cosign & entry log Rekor nggak ada',
  'landingExtras.sandbox.secrets.none': '0 secret kedetek di diff',
  'landingExtras.sandbox.secrets.live': '1 token kredensial live di .env.staging',
  'landingExtras.sandbox.reason.cosign': 'Digest Cosign belum terverifikasi',
  'landingExtras.sandbox.reason.secret': 'Secret hardcoded di diff',

  // ── Sandbox: tab artifact graph ──────────────────────────────────────────
  'landingExtras.sandbox.sbom.graph': 'GRAPH ARTEFAK CYCLONEDX 1.6 / SPDX 2.3',
  'landingExtras.sandbox.sbom.pinnedDigest': 'Digest Di-pin',
  'landingExtras.sandbox.sbom.sigstore': 'Bundle Sigstore',
  'landingExtras.sandbox.sbom.packages': 'Package Ter-index',
  'landingExtras.sandbox.sbom.purls': '418 PURL',
  'landingExtras.sandbox.sbom.blastRadius': 'Blast Radius Zero-Day',
  'landingExtras.sandbox.sbom.help':
    'Query PURL atau CVE apa pun ke semua microservice dalam satu kali jalan, terus ekspor bukti audit Markdown atau PDF yang udah diverifikasi SHA-256.',

  // ── Sandbox: tab MCP ─────────────────────────────────────────────────────
  'landingExtras.sandbox.mcp.title': 'TOOL CALL MCP THIN-WRAPPER',
  'landingExtras.sandbox.mcp.note':
    'Agent AI bisa nanya posture dan nyusun fix pakai token scoped, tapi nggak pernah bisa lewatin Segregation of Duties.',

  // ── Sandbox: ringkasan footer + metrik ───────────────────────────────────
  'landingExtras.sandbox.summary.fail': 'Exit code 1, {count} aturan policy dilanggar',
  'landingExtras.sandbox.summary.pass': 'Exit code 0, semua kriteria release fail-closed terpenuhi',
  'landingExtras.sandbox.summary.peak': 'RBVM Maks:',
  'landingExtras.sandbox.metric.rbac.label': 'Role RBAC Bawaan',
  'landingExtras.sandbox.metric.rbac.sub': 'Owner, AppSec, Dev, Auditor',
  'landingExtras.sandbox.metric.asvs.label': 'Assurance Berjalan',
  'landingExtras.sandbox.metric.asvs.sub': 'Test SoD & tenant fail-closed',
  'landingExtras.sandbox.metric.hmac.label': 'Ingestion CI Tanda Tangan',
  'landingExtras.sandbox.metric.hmac.sub': 'Verifikasi anti-replay 5 menit',
  'landingExtras.sandbox.metric.writes.label': 'Tulis DB Langsung dari Client',
  'landingExtras.sandbox.metric.writes.sub': 'Batas control plane teraudit',

  // ── Arsitektur: header + trust boundary ──────────────────────────────────
  'landingExtras.architecture.kicker': 'ARSITEKTUR KEAMANAN',
  'landingExtras.architecture.title.before': 'Isolasi tenant berlapis,',
  'landingExtras.architecture.title.highlight': 'zero bypass dari client',
  'landingExtras.architecture.boundary1.badge': 'TRUST BOUNDARY 01',
  'landingExtras.architecture.boundary1.title': 'Isolasi Tenant Zero-Trust',
  'landingExtras.architecture.boundary1.body':
    'Session HttpOnly dikelola server, dipasangkan dengan Row-Level Security yang ditegakkan database. Tulis langsung dari client dimatikan, jadi tiap perubahan state lewat control plane yang teraudit.',
  'landingExtras.architecture.boundary2.badge': 'TRUST BOUNDARY 02',
  'landingExtras.architecture.boundary2.title': 'Egress Guard',
  'landingExtras.architecture.boundary2.body':
    'Tiap URL webhook dan connector CI lewat validasi SSRF yang sadar DNS plus blokir redirect ketat. Kredensial dienkripsi at rest pakai AES-256-GCM dan selalu dimask di semua response.',
  'landingExtras.architecture.boundary3.badge': 'TRUST BOUNDARY 03',
  'landingExtras.architecture.boundary3.title': 'Assurance ASVS v5.0 Berjalan',
  'landingExtras.architecture.boundary3.body':
    'Diverifikasi terus terhadap kontrol OWASP ASVS v5.0: Segregation of Duties, isolasi antar-tenant yang ketat, handling artefak yang aman, dan audit trail immutable.',

  // ── Arsitektur: panel topologi ───────────────────────────────────────────
  'landingExtras.architecture.topology.kicker': 'Topologi Trust Boundary Interaktif',
  'landingExtras.architecture.topology.help':
    'Pilih node mana pun buat lihat batas kriptografis dan penegakan OWASP ASVS v5.0-nya.',
  'landingExtras.architecture.topology.badge': 'ZERO BYPASS CLIENT',
  'landingExtras.architecture.topology.active': 'AKTIF',
  'landingExtras.architecture.topology.guarantees': 'Jaminan Keamanan yang Ditegakkan',

  // ── Arsitektur: node topologi ────────────────────────────────────────────
  'landingExtras.architecture.node.ci.title': 'Pipeline CI/CD & Scanner',
  'landingExtras.architecture.node.ci.short': 'CI / Scanner',
  'landingExtras.architecture.node.ci.badge': 'HMAC-256 + Anti-Replay',
  'landingExtras.architecture.node.ci.summary':
    'GitHub Actions dan Jenkins push SARIF 2.1.0, SBOM CycloneDX/SPDX, dan bundle Cosign v3 yang ditandatangani pakai timestamp kriptografis plus dedup pengiriman.',
  'landingExtras.architecture.node.ci.g1':
    'Ingestion pipeline idempotent, retry CI nggak bikin findings dobel',
  'landingExtras.architecture.node.ci.g2':
    'Digest sha256 immutable wajib, tag :latest yang mutable ditolak',
  'landingExtras.architecture.node.ci.g3':
    'Gate fail-closed, release berhenti kalau control plane nggak bisa dihubungi',
  'landingExtras.architecture.node.control.title': 'Control Plane Keamanan yang Teraudit',
  'landingExtras.architecture.node.control.short': 'Security Control Plane',
  'landingExtras.architecture.node.control.badge': 'Penegakan Zero-Trust',
  'landingExtras.architecture.node.control.summary':
    'Satu batas penegakan buat tiap mutasi dan read sensitif: session diverifikasi server, policy role granular, validasi egress SSRF, dan enkripsi terautentikasi.',
  'landingExtras.architecture.node.control.g1':
    'Isolasi antar-tenant ketat di semua resource API',
  'landingExtras.architecture.node.control.g2':
    'Egress guard sadar DNS blokir metadata network privat & redirect',
  'landingExtras.architecture.node.control.g3':
    'Entry audit immutable atomik tercatat di tiap perubahan state',
  'landingExtras.architecture.node.db.title': 'RLS Database & Vault Artefak Privat',
  'landingExtras.architecture.node.db.short': 'RLS Database + Vault',
  'landingExtras.architecture.node.db.badge': 'Nol Tulis Langsung dari Client',
  'landingExtras.architecture.node.db.summary':
    'Row-Level Security ditegakkan database di semua record tenant, stream run live read-only, dan penyimpanan artefak SARIF/SBOM privat yang dikompresi.',
  'landingExtras.architecture.node.db.g1':
    'Tulis langsung dari client dimatikan di layer izin database',
  'landingExtras.architecture.node.db.g2':
    'Kredensial dan signing key terenkripsi, cuma ada di server',
  'landingExtras.architecture.node.db.g3':
    'Header download attachment dikeraskan plus cek integritas SHA-256',
  'landingExtras.architecture.node.mcp.title': 'Agent AI MCP Thin-Wrapper',
  'landingExtras.architecture.node.mcp.short': 'Agent AI MCP',
  'landingExtras.architecture.node.mcp.badge': 'Zero Bypass Data Layer',
  'landingExtras.architecture.node.mcp.summary':
    'Cursor, Claude Code, dan OpenCode nyambung lewat Streamable HTTP atau stdio pakai token scoped hashed dengan privilege minimum, semua lewat control plane.',
  'landingExtras.architecture.node.mcp.g1': 'Nol kredensial database langsung atau akses SQL mentah',
  'landingExtras.architecture.node.mcp.g2':
    'Segregation of Duties bikin agent nggak bisa approve waiver risiko',
  'landingExtras.architecture.node.mcp.g3':
    'Revoke token instan, dengan atribusi audit per token',

  // ── Arsitektur: matriks RBAC ─────────────────────────────────────────────
  'landingExtras.architecture.rbac.kicker': 'Segregation of Duties Berbasis Role',
  'landingExtras.architecture.rbac.aria': 'Role RBAC workspace',
  'landingExtras.architecture.rbac.scope.owner':
    'Governance workspace penuh, guardrail keamanan & kontrol membership',
  'landingExtras.architecture.rbac.scope.appsec':
    'Policy gate, triage risiko, supply chain & routing alert',
  'landingExtras.architecture.rbac.scope.developer':
    'Alur remediasi & trigger pipeline scan-only',
  'landingExtras.architecture.rbac.scope.auditor':
    'Inspeksi read-only ketat & ekspor bukti compliance',
  'landingExtras.architecture.rbac.action.approveRisk':
    'Approve Risk Acceptance & False Positive',
  'landingExtras.architecture.rbac.action.egress': 'Ubah Egress Allowlist & Retention',
  'landingExtras.architecture.rbac.action.exportEvidence': 'Ekspor Bukti Audit (MD / PDF)',
  'landingExtras.architecture.rbac.action.mcpTokens': 'Terbitkan & Revoke Token MCP Scoped',
  'landingExtras.architecture.rbac.action.moveFinding':
    'Pindah Finding ke In Progress / Resolved',
  'landingExtras.architecture.rbac.action.approveRiskSod':
    'Approve Risk Acceptance (SoD Guard)',
  'landingExtras.architecture.rbac.action.connectors': 'Kelola Connector & Log Workspace',
  'landingExtras.architecture.rbac.action.readFindings':
    'Baca Findings, SBOM, Cosign & Audit Log',
  'landingExtras.architecture.rbac.action.triage': 'Triage Finding atau Ubah Policy',
  'landingExtras.architecture.rbac.action.ingest': 'Ingest Artefak atau Trigger Scan CI',
  'landingExtras.architecture.rbac.allowed': 'DIIZINKAN',
  'landingExtras.architecture.rbac.denied': 'DITOLAK POLICY',

  // ── Manifesto ────────────────────────────────────────────────────────────
  'landingExtras.manifesto.kicker': 'KENAPA CONTROL PLANE BERBASIS RISIKO',
  'landingExtras.manifesto.word.security': 'Tim',
  'landingExtras.manifesto.word.teams': 'security',
  'landingExtras.manifesto.word.drown': 'tenggelam',
  'landingExtras.manifesto.word.in': 'dalam',
  'landingExtras.manifesto.word.flat': 'alert',
  'landingExtras.manifesto.word.cvss': 'CVSS',
  'landingExtras.manifesto.word.alerts': 'flat.',
  'landingExtras.manifesto.word.brand': 'DevSecOps',
  'landingExtras.manifesto.word.brandHub': 'Hub',
  'landingExtras.manifesto.word.correlates': 'mengorelasikan',
  'landingExtras.manifesto.word.sarif': 'SARIF 2.1.0,',
  'landingExtras.manifesto.word.epss': 'FIRST EPSS,',
  'landingExtras.manifesto.word.kev': 'CISA KEV,',
  'landingExtras.manifesto.word.and': 'dan',
  'landingExtras.manifesto.word.immutable': 'digest',
  'landingExtras.manifesto.word.cosign': 'Cosign,',
  'landingExtras.manifesto.word.so': 'yang immutable,',
  'landingExtras.manifesto.word.only': 'jadi cuma',
  'landingExtras.manifesto.word.exploitPaths': 'jalur exploit nyata',
  'landingExtras.manifesto.word.block': 'yang ngeblok',
  'landingExtras.manifesto.word.production': 'produksi.',

  // ── Pipeline stack ───────────────────────────────────────────────────────
  'landingExtras.pipeline.kicker': 'KOREOGRAFI PIPELINE',
  'landingExtras.pipeline.title': 'Empat stage dari commit sampai deploy terverifikasi.',
  'landingExtras.pipeline.body':
    'Scroll pelan-pelan, itu trust chain persis yang ditegakkan di tiap pull request dan release.',
  'landingExtras.pipeline.stage': 'Tahap',
  'landingExtras.pipeline.stage1.tag': 'SARIF 2.1.0 + HMAC',
  'landingExtras.pipeline.stage1.title': 'Ingestion CI Tanda Tangan dengan Idempotensi 4-Tuple',
  'landingExtras.pipeline.stage1.body':
    'GitHub Actions dan Jenkins push payload SARIF dari Semgrep & Trivy, ditandatangani HMAC-SHA256 plus timestamp anti-replay 5 menit. Retry CI yang dobel nggak akan ngembangin jumlah finding.',
  'landingExtras.pipeline.stage1.meta': 'POST /api/v1/ingest/sarif  ·  Arsip gzip privat',
  'landingExtras.pipeline.stage2.tag': 'FIRST EPSS + CISA KEV',
  'landingExtras.pipeline.stage2.title': 'Prioritas RBVM Komposit & MTTR yang Jujur',
  'landingExtras.pipeline.stage2.body':
    'Tiap finding diperkaya dari feed threat-intel dan dibobot pakai exposure service. Timestamp first-seen yang persisten bikin MTTR tetap akurat walau di-rescan.',
  'landingExtras.pipeline.stage2.meta': 'CVSS 35% + EPSS 30% + KEV 25% + Exposure 15%',
  'landingExtras.pipeline.stage3.tag': 'PUTUSAN FAIL-CLOSED',
  'landingExtras.pipeline.stage3.title': 'Policy Gate Pusat Blokir Jalur Exploit',
  'landingExtras.pipeline.stage3.body':
    'Finding KEV yang belum di-triage, secret hardcoded, atau control plane yang nggak bisa dihubungi langsung balikin FAIL (exit 1). Risk acceptance wajib approval AppSec/Owner lewat SoD, dengan batas expiry.',
  'landingExtras.pipeline.stage3.meta': 'Segregation of Duties  ·  Audit Trail Immutable',
  'landingExtras.pipeline.stage4.tag': 'SUPPLY CHAIN + BUKTI',
  'landingExtras.pipeline.stage4.title': 'Digest Cosign v3, Cari SBOM & PDF Sekali Klik',
  'landingExtras.pipeline.stage4.body':
    'Pin deploy produksi ke digest sha256 immutable, lacak CVE baru di semua SBOM microservice dalam satu query, dan ekspor paket audit Markdown atau PDF yang diverifikasi SHA-256.',
  'landingExtras.pipeline.stage4.meta': 'CycloneDX 1.6  ·  SPDX 2.3  ·  Sigstore Rekor'
};
