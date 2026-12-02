import type { pagesDEn } from './en.pagesD';

/**
 * Indonesian strings for Settings, Profile, Workspaces, MCP tokens, Connectors, Audit Logs.
 * Tone: casual senior dev. Technical terms stay in English.
 */
export const pagesDId: Record<keyof typeof pagesDEn, string> = {
  // ── Settings: page chrome ─────────────────────────────────────────────────
  'pagesD.settings.title': 'Setelan Workspace',
  'pagesD.settings.subtitle':
    'Atur scoring RBVM, feed threat intel, guardrail SSRF, retensi, dan RBAC workspace.',
  'pagesD.settings.readOnly': 'Hanya Baca',
  'pagesD.settings.saveChanges': 'Simpan Perubahan',
  'pagesD.settings.restoreDefaults': 'Kembalikan ke default',
  'pagesD.settings.status.defaultsRestored': 'Target SLA, bobot risiko, dan retensi kembali ke nilai pabrik; reset tercatat di audit log.',
  'pagesD.settings.toast.defaultsRestored': 'Nilai default dipulihkan.',
  'pagesD.settings.error.restoreDefaults': 'Gagal memulihkan nilai default.',
  'pagesD.settings.loadingPermissions': 'Memuat permission...',
  'pagesD.settings.status.saving': 'Menyimpan setelan...',
  'pagesD.settings.status.saved': 'Setelan tersimpan dan tercatat di audit log.',
  'pagesD.settings.status.syncDone': 'Sinkron EPSS + CISA KEV selesai.',
  'pagesD.settings.status.retentionPruned':
    'Retensi membersihkan {count} arsip SARIF yang kedaluwarsa.',
  'pagesD.settings.toast.saved': 'Setelan workspace tersimpan.',
  'pagesD.settings.toast.syncDone': 'Sinkron EPSS + CISA KEV selesai.',
  'pagesD.settings.toast.retentionDone':
    'Bersih-bersih retensi selesai: {count} arsip SARIF kedaluwarsa dihapus.',
  'pagesD.settings.toast.memberAdded': 'Member workspace ditambahkan.',
  'pagesD.settings.toast.memberRoleUpdated': 'Role member diperbarui.',
  'pagesD.settings.toast.memberRemoved': 'Member dikeluarkan dari workspace.',
  'pagesD.settings.error.save': 'Gagal menyimpan setelan.',
  'pagesD.settings.error.sync': 'Gagal sinkron feed threat intel.',
  'pagesD.settings.error.retention': 'Bersih-bersih retensi gagal.',
  'pagesD.settings.error.memberAdd': 'Gagal menambah member.',
  'pagesD.settings.error.memberRole': 'Gagal update role member.',
  'pagesD.settings.error.memberRemove': 'Gagal mengeluarkan member.',

  // ── Settings: tabs ────────────────────────────────────────────────────────
  'pagesD.settings.tab.general': 'Umum & Workspace',
  'pagesD.settings.tab.rbvm': 'RBVM & Kebijakan SLA',
  'pagesD.settings.tab.threatIntel': 'Feed Threat Intel',
  'pagesD.settings.tab.security': 'Keamanan & Guardrail',
  'pagesD.settings.tab.notifications': 'Notifikasi',
  'pagesD.settings.tab.members': 'Member & RBAC',

  // ── Settings: general ─────────────────────────────────────────────────────
  'pagesD.settings.general.ownerOnly': 'Khusus Owner',
  'pagesD.settings.general.description': 'Mode operasi, timezone, dan retensi artefak SARIF.',
  'pagesD.settings.general.mode': 'Mode Workspace',
  'pagesD.settings.general.mode.personal': 'Personal',
  'pagesD.settings.general.mode.team': 'Tim',
  'pagesD.settings.general.timezone': 'Timezone',
  'pagesD.settings.general.retention': 'Retensi SARIF Mentah (hari)',

  // ── Settings: RBVM & SLA ──────────────────────────────────────────────────
  'pagesD.settings.rbvm.description':
    'Bobot risiko komposit (CVSS {cvss}%, EPSS {epss}%, KEV {kev}%, Exposure {exposure}%) dan target SLA MTTR yang bisa diubah.',
  'pagesD.settings.rbvm.sla.kev': 'SLA KEV / P0 (hari)',
  'pagesD.settings.rbvm.sla.p1': 'SLA P1 High (hari)',
  'pagesD.settings.rbvm.sla.p2': 'SLA P2 Medium (hari)',
  'pagesD.settings.rbvm.sla.p3': 'SLA P3 Low (hari)',
  'pagesD.settings.rbvm.maxAcceptance': 'Durasi Maksimal Risk Acceptance (hari)',

  // ── Settings: threat intel ────────────────────────────────────────────────
  'pagesD.settings.threat.description':
    'Cache threat-intelligence terkelola untuk FIRST EPSS dan CISA KEV (nggak butuh API key).',
  'pagesD.settings.threat.cached': 'CVE ter-cache:',
  'pagesD.settings.threat.lastSync': 'Sinkron EPSS / KEV terakhir:',
  'pagesD.settings.threat.never': 'Belum pernah sinkron',
  'pagesD.settings.threat.sync': 'Sinkron Feed Sekarang',
  'pagesD.settings.threat.syncing': 'Sinkron Feed...',

  // ── Settings: security & guardrails ───────────────────────────────────────
  'pagesD.settings.security.description':
    'Allowlist SSRF, status key AES-256-GCM, dan webhook signing secret yang disamarkan.',
  'pagesD.settings.security.activeKey': 'Encryption Key Aktif:',
  'pagesD.settings.security.webhookSecret': 'Webhook Signing Secret (Disamarkan)',
  'pagesD.settings.security.webhookNotConfigured':
    'Belum dikonfigurasi (pakai HMAC key default dari environment)',
  'pagesD.settings.security.allowlist':
    'Allowlist Connector Privat (host/CIDR dipisah koma)',
  'pagesD.settings.security.allowlistHint':
    'Range link-local dan cloud metadata diblokir permanen.',
  'pagesD.settings.security.cleanup.title': 'Bersih-bersih Retensi Arsip SARIF',
  'pagesD.settings.security.cleanup.description':
    'Hapus file .sarif.gz terkompresi yang sudah lewat {days} hari dari private storage.',
  'pagesD.settings.security.cleanup.hint':
    'Findings, audit log, dan histori kecepatan remediasi tetap utuh.',
  'pagesD.settings.security.cleanup.action': 'Jalankan Bersih-bersih',
  'pagesD.settings.security.cleanup.dialogTitle': 'Jalankan Bersih-bersih Retensi SARIF?',
  'pagesD.settings.security.cleanup.dialogDescription':
    'Cuma arsip .sarif.gz kedaluwarsa yang lebih lama dari {days} hari yang dihapus permanen dari private storage. Semua findings, audit log, dan histori MTTR tetap aman.',
  'pagesD.settings.security.cleanup.running': 'Menghapus...',
  'pagesD.settings.security.cleanup.runNow': 'Jalankan Sekarang',

  // ── Settings: notifications ───────────────────────────────────────────────
  'pagesD.settings.notifications.alertTitle': 'Default Alert Workspace',
  'pagesD.settings.notifications.alertDescription':
    'Ambang routing alert default yang disimpan di setelan workspace.',
  'pagesD.settings.notifications.gateFail': 'Alert instan saat Policy Gate FAIL',
  'pagesD.settings.notifications.kev': 'Alert instan saat CISA KEV terdeteksi',
  'pagesD.settings.notifications.p1': 'Alert untuk findings P1 High',

  // ── Settings: members & RBAC ──────────────────────────────────────────────
  'pagesD.settings.members.description':
    'Kelola keanggotaan workspace dengan Segregation of Duties dan proteksi Last-Owner.',
  'pagesD.settings.members.readOnly': 'Hanya Baca',
  'pagesD.settings.members.invite': 'Undang Member',
  'pagesD.settings.members.loading': 'Memuat member...',
  'pagesD.settings.members.empty': 'Belum ada member di workspace ini.',
  'pagesD.settings.members.added': 'Ditambahkan {date}',
  'pagesD.settings.members.roleAria': 'Role untuk {userId}',
  'pagesD.settings.members.lastOwner': 'Workspace minimal harus punya satu Owner aktif',
  'pagesD.settings.members.changeRole': 'Ubah role member',
  'pagesD.settings.members.confirm': 'Konfirmasi',
  'pagesD.settings.members.remove': 'Keluarkan member',
  'pagesD.settings.members.inviteTitle': 'Undang Member Workspace',
  'pagesD.settings.members.inviteDescription':
    'Beri anggota terdaftar akses ke workspace ini lewat email dengan role RBAC tertentu.',
  'pagesD.settings.members.userUuid': 'User UUID',
  'pagesD.settings.members.role': 'Role',
  'pagesD.settings.members.adding': 'Menambahkan...',
  'pagesD.settings.members.add': 'Tambah Member',

  // ── Profile ───────────────────────────────────────────────────────────────
  'pagesD.profile.title': 'Profil & Keamanan',
  'pagesD.profile.subtitle':
    'Kelola akun pribadimu, password, session perangkat yang aktif, dan token CLI pribadi.',
  'pagesD.profile.loading': 'Memuat profil...',
  'pagesD.profile.tab.account': 'Akun',
  'pagesD.profile.tab.display': 'Tampilan',
  'pagesD.profile.tab.security': 'Keamanan',
  'pagesD.profile.tab.sessions': 'Session Aktif',
  'pagesD.profile.tab.tokens': 'Token CLI Pribadi',
  'pagesD.profile.display.title': 'Preferensi tampilan',
  'pagesD.profile.display.description': 'Atur kerapatan tabel dan halaman yang dibuka setelah login.',
  'pagesD.profile.display.density': 'Kerapatan tabel',
  'pagesD.profile.display.densityComfortable': 'Nyaman',
  'pagesD.profile.display.densityCompact': 'Padat',
  'pagesD.profile.display.landing': 'Halaman mendarat',
  'pagesD.profile.display.landingOverview': 'Overview',
  'pagesD.profile.display.landingFindings': 'Temuan',
  'pagesD.profile.display.landingScanRuns': 'Scan run',
  'pagesD.profile.display.landingNotifications': 'Notifikasi',
  'pagesD.profile.display.saved': 'Preferensi tampilan disimpan',
  'pagesD.profile.display.hint': 'Disimpan di browser ini dan langsung berlaku; halaman mendarat juga diingat saat sesi baru.',
  'pagesD.profile.notice.accountSaved': 'Profil akun diperbarui.',
  'pagesD.profile.notice.accountFailed': 'Gagal update profil.',
  'pagesD.profile.notice.passwordFailed': 'Update password gagal.',
  'pagesD.profile.notice.passwordUpdated':
    'Password diperbarui dan session di perangkat lain dicabut.',
  'pagesD.profile.notice.sessionRevoked': 'Session dicabut.',
  'pagesD.profile.notice.othersRevoked': '{count} session di perangkat lain dicabut.',
  'pagesD.profile.notice.allSessionsRevoked': 'Semua session perangkat dicabut.',
  'pagesD.profile.account.title': 'Identitas Akun',
  'pagesD.profile.account.description': 'Detail profil pribadi dan keanggotaan workspace.',
  'pagesD.profile.account.fullName': 'Nama Lengkap',
  'pagesD.profile.account.avatarUrl': 'Avatar URL',
  'pagesD.profile.account.save': 'Simpan Akun',
  'pagesD.profile.account.workspaces': 'Workspace & Role',
  'pagesD.profile.security.changeTitle': 'Ganti Password',
  'pagesD.profile.security.changeDescription':
    'Butuh password saat ini (Argon2id, min. 12 karakter). Perangkat lain langsung dicabut.',
  'pagesD.profile.security.current': 'Password Saat Ini',
  'pagesD.profile.security.new': 'Password Baru (min. 12 karakter)',
  'pagesD.profile.security.update': 'Update Password',
  'pagesD.profile.security.twofaTitle': 'Autentikasi Dua Faktor (2FA / TOTP)',
  'pagesD.profile.security.twofaDescription':
    'Slot enrollment aplikasi authenticator sudah disiapkan untuk hardening SaaS Phase 4.',
  'pagesD.profile.security.twofaReady': 'TOTP Siap',
  'pagesD.profile.sessions.description':
    'Session cookie HttpOnly di semua perangkat yang kamu pakai untuk login.',
  'pagesD.profile.sessions.logoutOthers': 'Logout perangkat lain',
  'pagesD.profile.sessions.revokeAll': 'Cabut Semua Session',
  'pagesD.profile.sessions.empty': 'Belum ada session aktif yang dimuat.',
  'pagesD.profile.sessions.current': 'Session Saat Ini',
  'pagesD.profile.sessions.meta': 'IP {ip} · Terakhir aktif {time}',
  'pagesD.profile.sessions.revoke': 'Cabut',
  'pagesD.profile.tokens.title': 'Token CLI & MCP Workspace',
  'pagesD.profile.tokens.description':
    'Token least-privilege untuk AI coding agent dan otomasi CLI.',
  'pagesD.profile.tokens.manage': 'Kelola MCP Token',
  'pagesD.profile.tokens.forbidden':
    'Menerbitkan dan melihat MCP token ber-scope butuh permission Owner atau AppSec di workspace ini.',
  'pagesD.profile.tokens.empty':
    'Belum ada MCP token di workspace ini. Pakai Kelola MCP Token buat menerbitkan token ber-scope.',
  'pagesD.profile.tokens.meta': 'Kedaluwarsa {date} · Terakhir dipakai {time}',
  'pagesD.profile.tokens.never': 'Belum pernah',
  'pagesD.profile.dialog.revokeAllTitle': 'Cabut Semua Session Aktif?',
  'pagesD.profile.dialog.revokeAllDescription':
    'Kamu langsung logout dari semua perangkat aktif, termasuk browser ini, cookie session HttpOnly dibersihkan, lalu kamu dikembalikan ke halaman login.',
  'pagesD.profile.dialog.revoking': 'Mencabut...',
  'pagesD.profile.dialog.revokeAllConfirm': 'Cabut Semua & Logout',

  // ── Workspaces ────────────────────────────────────────────────────────────
  'pagesD.workspaces.title': 'Workspace',
  'pagesD.workspaces.subtitle':
    'Kelola workspace DevSecOps yang terisolasi, scope aktif, dan akses berbasis role.',
  'pagesD.workspaces.new': 'Workspace Baru',
  'pagesD.workspaces.cardTitle': 'Workspace Kamu',
  'pagesD.workspaces.cardDescription':
    'Pilih workspace aktif buat membatasi services, findings, connector, dan release gate.',
  'pagesD.workspaces.loading': 'Memuat workspace...',
  'pagesD.workspaces.empty': 'Belum ada keanggotaan workspace.',
  'pagesD.workspaces.active': 'Aktif',
  'pagesD.workspaces.members.summary': '{count} anggota',
  'pagesD.workspaces.members.show': 'Lihat anggota',
  'pagesD.workspaces.members.hide': 'Sembunyikan anggota',
  'pagesD.workspaces.members.loading': 'Memuat anggota...',
  'pagesD.workspaces.members.empty': 'Belum ada anggota',
  'pagesD.workspaces.rename': 'Ubah Nama',
  'pagesD.workspaces.current': 'Sedang Aktif',
  'pagesD.workspaces.switching': 'Beralih...',
  'pagesD.workspaces.switch': 'Pindah',
  'pagesD.workspaces.toast.switched': 'Berpindah ke {name}',
  'pagesD.workspaces.toast.switchFailed': 'Gagal pindah workspace',
  'pagesD.workspaces.toast.renamed': 'Nama workspace diperbarui',
  'pagesD.workspaces.toast.renameFailed': 'Nggak bisa mengganti nama workspace',
  'pagesD.workspaces.error.nameTooShort': 'Nama workspace minimal 2 karakter.',
  'pagesD.workspaces.renameTitle': 'Ubah Nama Workspace',
  'pagesD.workspaces.renameDescription': 'Perbarui nama tampilan workspace ini.',
  'pagesD.workspaces.nameLabel': 'Nama Workspace',
  'pagesD.workspaces.saving': 'Menyimpan...',
  'pagesD.workspaces.saveName': 'Simpan Nama',

  // ── Create workspace dialog ───────────────────────────────────────────────
  'pagesD.workspaceCreate.title': 'Buat Workspace',
  'pagesD.workspaceCreate.description':
    'Siapkan workspace terisolasi dengan services, release policy, dan permission tim sendiri.',
  'pagesD.workspaceCreate.name': 'Nama Workspace',
  'pagesD.workspaceCreate.namePlaceholder': 'mis. Payments Platform',
  'pagesD.workspaceCreate.slug': 'Identifier Workspace (Slug)',
  'pagesD.workspaceCreate.previewLabel': 'Preview:',
  'pagesD.workspaceCreate.timezone': 'Timezone Default',
  'pagesD.workspaceCreate.creating': 'Membuat...',
  'pagesD.workspaceCreate.submit': 'Buat Workspace',
  'pagesD.workspaceCreate.error.nameTooShort': 'Nama workspace minimal 2 karakter.',
  'pagesD.workspaceCreate.error.createFailed': 'Nggak bisa membuat workspace',
  'pagesD.workspaceCreate.toast.switched': 'Berpindah ke {name}',

  // ── MCP tokens ────────────────────────────────────────────────────────────
  'pagesD.mcp.forbiddenTitle': 'Khusus Owner / AppSec',
  'pagesD.mcp.forbiddenDescription':
    'MCP token ber-scope cuma bisa dikelola Workspace Owner atau engineer AppSec.',
  'pagesD.mcp.title': 'Token MCP & API',
  'pagesD.mcp.subtitle':
    'Terbitkan token least-privilege ber-hash SHA-256 untuk Cursor, Claude Code, Codex, dan OpenCode lewat MCP server thin-wrapper.',
  'pagesD.mcp.create': 'Buat MCP Token',
  'pagesD.mcp.listTitle': 'MCP Token Ber-scope',
  'pagesD.mcp.listDescription':
    'Token plaintext cuma ditampilkan sekali saat dibuat dan disimpan murni sebagai hash SHA-256.',
  'pagesD.mcp.col.name': 'Nama',
  'pagesD.mcp.col.prefix': 'Prefix',
  'pagesD.mcp.col.scopes': 'Scope',
  'pagesD.mcp.col.status': 'Status',
  'pagesD.mcp.col.expires': 'Kedaluwarsa',
  'pagesD.mcp.col.lastUsed': 'Terakhir Dipakai',
  'pagesD.mcp.col.action': 'Aksi',
  'pagesD.mcp.loading': 'Memuat token...',
  'pagesD.mcp.empty': 'Belum ada MCP token yang diterbitkan.',
  'pagesD.mcp.revoke': 'Cabut',
  'pagesD.mcp.never': 'Belum pernah',
  'pagesD.mcp.scope.read': 'Baca KPI, findings, SBOM, dan scan run',
  'pagesD.mcp.scope.trigger': 'Trigger CI run khusus scan (nggak pernah deploy)',
  'pagesD.mcp.scope.triage': 'Pindahkan findings ke in_progress/resolved (tanpa risk waiver)',
  'pagesD.mcp.error.nameRequired': 'Isi nama token dan minimal satu scope.',
  'pagesD.mcp.error.createFailed': 'Gagal membuat MCP token',
  'pagesD.mcp.error.revokeFailed': 'Gagal mencabut MCP token',
  'pagesD.mcp.toast.created':
    'MCP token ber-scope dibuat. Salin sekarang, nanti nggak ditampilkan lagi.',
  'pagesD.mcp.toast.revoked': 'MCP token langsung dicabut',
  'pagesD.mcp.toast.copied': 'Tersalin: {label}',
  'pagesD.mcp.copyLabel.agentPrompt': 'Agent Master Prompt',
  'pagesD.mcp.copyLabel.token': 'MCP token',
  'pagesD.mcp.copyLabel.http': 'mcp.json Streamable HTTP',
  'pagesD.mcp.copyLabel.stdio': 'mcp.json stdio',
  'pagesD.mcp.dialog.title': 'Buat MCP Token Ber-scope',
  'pagesD.mcp.dialog.descriptionCreated':
    'Salin token dan konfigurasi mcp.json di bawah. Plaintext nggak akan ditampilkan lagi.',
  'pagesD.mcp.dialog.descriptionCreate':
    'Pilih scope least-privilege dan masa berlaku buat IDE atau AI agent ini.',
  'pagesD.mcp.dialog.tokenName': 'Nama Token',
  'pagesD.mcp.dialog.tokenNamePlaceholder': 'mis. cursor-local-dev',
  'pagesD.mcp.dialog.expiresIn': 'Kedaluwarsa Dalam (hari)',
  'pagesD.mcp.dialog.scopes': 'Scope yang Diizinkan',
  'pagesD.mcp.dialog.creating': 'Membuat...',
  'pagesD.mcp.dialog.generate': 'Generate Token',
  'pagesD.mcp.dialog.plaintext': 'Token Plaintext (Ditampilkan Sekali)',
  'pagesD.mcp.dialog.copyAria': 'Salin token MCP plaintext',
  'pagesD.mcp.dialog.quickConnect': 'Quick Connect Coding Agent',
  'pagesD.mcp.dialog.copyPrompt': 'Salin Agent Prompt',
  'pagesD.mcp.dialog.includeToken':
    'Sertakan token sekali pakai ini di prompt (default mati; simpan cuma di env lokal)',
  'pagesD.mcp.dialog.tabHttp': 'Streamable HTTP',
  'pagesD.mcp.dialog.tabStdio': 'stdio (Cursor / Claude Code / OpenCode)',
  'pagesD.mcp.dialog.copyHttp': 'Salin mcp.json (HTTP)',
  'pagesD.mcp.dialog.copyStdio': 'Salin mcp.json (stdio)',
  'pagesD.mcp.dialog.done': 'Selesai',

  // ── Connectors ────────────────────────────────────────────────────────────
  'pagesD.connectors.title': 'Connector CI & SCM',
  'pagesD.connectors.subtitle':
    'Validasi health connector atau tarik metadata read-only. Buat trigger build CI atau security scan, pakai Run Scan dari Services atau Scan Runs.',
  'pagesD.connectors.add': 'Tambah Connector',
  'pagesD.connectors.loading': 'Memuat connector...',
  'pagesD.connectors.loadingPermissions': 'Memuat permission...',
  'pagesD.connectors.empty.title': 'Belum Ada Connector CI',
  'pagesD.connectors.empty.description':
    'Hubungkan GitHub Actions, Jenkins, atau GitLab CI buat sinkron scan run dan terima webhook bertanda tangan.',
  'pagesD.connectors.lastSynced': 'Sinkron Terakhir',
  'pagesD.connectors.lastWebhook': 'Webhook Terakhir',
  'pagesD.connectors.never': 'Belum pernah',
  'pagesD.connectors.readOnly': 'Hanya Baca',
  'pagesD.connectors.testing': 'Menguji...',
  'pagesD.connectors.test': 'Tes Koneksi',
  'pagesD.connectors.syncing': 'Sinkron...',
  'pagesD.connectors.syncNowCooldown': 'Sinkron Sekarang ({seconds}s)',
  'pagesD.connectors.syncNow': 'Sinkron Sekarang',
  'pagesD.connectors.queued': 'Baru saja (masuk antrean)',
  'pagesD.connectors.editAria': 'Edit connector',
  'pagesD.connectors.deleteAria': 'Hapus connector',
  'pagesD.connectors.dialog.editTitle': 'Edit Connector CI',
  'pagesD.connectors.dialog.addTitle': 'Tambah Connector CI',
  'pagesD.connectors.dialog.editDescription':
    'Perbarui metadata connector. Biarkan kredensial kosong biar secret terenkripsi yang lama tetap dipakai.',
  'pagesD.connectors.dialog.addDescription':
    'Kredensial dienkripsi saat disimpan pakai AES-256-GCM + AAD tenant dan dilindungi guard SSRF.',
  'pagesD.connectors.dialog.provider': 'Provider',
  'pagesD.connectors.dialog.displayName': 'Nama Tampilan',
  'pagesD.connectors.dialog.displayNamePlaceholder': 'mis. Payments GitHub Actions',
  'pagesD.connectors.dialog.baseUrl': 'Base URL',
  'pagesD.connectors.dialog.repository': 'Repository (owner/repo)',
  'pagesD.connectors.dialog.workflow': 'Workflow ID / File',
  'pagesD.connectors.dialog.githubApp': 'GitHub App',
  'pagesD.connectors.dialog.pat': 'Fine-Grained PAT',
  'pagesD.connectors.dialog.appId': 'App ID',
  'pagesD.connectors.dialog.installationId': 'Installation ID',
  'pagesD.connectors.dialog.privateKey': 'Private Key PEM',
  'pagesD.connectors.dialog.rotateToken':
    'Rotate API Token (opsional, kosongkan biar yang lama tetap dipakai)',
  'pagesD.connectors.dialog.apiToken': 'API Token',
  'pagesD.connectors.dialog.tokenPlaceholderEdit': 'Kosongkan biar secret sekarang tetap dipakai',
  'pagesD.connectors.dialog.tokenPlaceholderNew': 'github_pat_... / token',
  'pagesD.connectors.dialog.saving': 'Menyimpan...',
  'pagesD.connectors.dialog.saveChanges': 'Simpan Perubahan',
  'pagesD.connectors.dialog.save': 'Simpan Connector',
  'pagesD.connectors.dialog.deleteTitle': 'Arsipkan Connector?',
  'pagesD.connectors.dialog.deleteDescription':
    'Keluarkan "{name}" dari daftar aktif. Kredensial tetap terenkripsi dan connector bisa dipulihkan dari Sampah dalam 30 hari.',
  'pagesD.connectors.dialog.deleting': 'Mengarsipkan...',
  'pagesD.connectors.dialog.delete': 'Arsipkan Connector',
  'pagesD.connectors.error.requiredNameUrl': 'Isi nama tampilan dan base URL.',
  'pagesD.connectors.error.credentialsRequired':
    'Kredensial wajib diisi saat membuat connector.',
  'pagesD.connectors.error.save': 'Gagal menyimpan connector',
  'pagesD.connectors.error.delete': 'Gagal menghapus connector.',
  'pagesD.connectors.toast.updated': 'Connector diperbarui.',
  'pagesD.connectors.toast.created': 'Connector dibuat dan dienkripsi dengan AES-256-GCM',
  'pagesD.connectors.toast.deleted': 'Connector dihapus.',

  // ── Audit logs ────────────────────────────────────────────────────────────
  'pagesD.audit.title': 'Audit Log',
  'pagesD.audit.badge': 'Immutable · Append-Only',
  'pagesD.audit.subtitle':
    'Catatan tamper-evident untuk keputusan triage, perubahan policy, login SSO, dan aktivitas agent MCP.',
  'pagesD.audit.liveTail': 'Live Tail (15s)',
  'pagesD.audit.refresh': 'Muat Ulang',
  'pagesD.audit.exportCsv': 'Ekspor CSV',
  'pagesD.audit.exportJson': 'Ekspor JSON',
  'pagesD.audit.filter.title': 'Filter Event',
  'pagesD.audit.filter.summary':
    'Menampilkan {shown} dari {total} event yang dimuat (offset halaman {offset})',
  'pagesD.audit.filter.lastUpdated': 'terakhir update {time}',
  'pagesD.audit.filter.timeRangeAria': 'Filter rentang waktu',
  'pagesD.audit.filter.actionPlaceholder':
    'Filter berdasarkan action (mis. policy.updated, evidence_exported)',
  'pagesD.audit.filter.actorPlaceholder': 'Filter berdasarkan actor (email atau mcp_token:...)',
  'pagesD.audit.filter.allTime': 'Semua waktu',
  'pagesD.audit.filter.last24h': '24 jam terakhir',
  'pagesD.audit.filter.last7d': '7 hari terakhir',
  'pagesD.audit.filter.last30d': '30 hari terakhir',
  'pagesD.audit.loadingPermissions': 'Memuat permission...',
  'pagesD.audit.loading': 'Memuat audit trail...',
  'pagesD.audit.error.load': 'Gagal memuat audit log.',
  'pagesD.audit.empty': 'Nggak ada event audit yang cocok dengan filter sekarang.',
  'pagesD.audit.reason': 'Alasan:',
  'pagesD.audit.prev': 'Halaman Sebelumnya',
  'pagesD.audit.next': 'Halaman Berikutnya',
  'pagesD.audit.offset': 'Offset {offset}',

  'pagesD.connectors.trigger.action': 'Jalankan build',
  'pagesD.connectors.trigger.title': 'Antre build Jenkins',
  'pagesD.connectors.trigger.description': 'Hub mengirim request terautentikasi ke Jenkins. Pipeline-nya nanti mengirim laporan SARIF balik ke sini.',
  'pagesD.connectors.trigger.jobLabel': 'Nama job Jenkins',
  'pagesD.connectors.trigger.jobHint': 'Job di dalam folder boleh (folder/job). Otomatis disimpan ke connector setelah jalan sekali.',
  'pagesD.connectors.trigger.submit': 'Antre build',
  'pagesD.connectors.trigger.queueing': 'Mengantre…',
  'pagesD.connectors.trigger.queued': 'Build masuk antrean: {job}',
  'pagesD.connectors.trigger.failed': 'Gagal menghubungi Jenkins',
};
