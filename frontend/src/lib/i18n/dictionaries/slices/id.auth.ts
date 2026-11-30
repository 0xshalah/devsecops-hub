import type { authEn } from './en.auth';

/**
 * Auth slice, Bahasa Indonesia (+62 mode): santai, langsung, istilah teknis tetap Inggris.
 * Aturan keras: tidak ada em dash. Pakai koma, titik, titik dua, atau "·".
 */
export const authId: Record<keyof typeof authEn, string> = {
  // ── Shared auth shell ─────────────────────────────────────────────────────
  'auth.shell.backHome': 'Balik ke Beranda',
  'auth.shell.footer.controlPlane': 'CONTROL PLANE KEAMANAN FAIL-CLOSED',
  'auth.shell.footer.session': 'SESSION HTTPONLY · ASVS V5.0',
  'auth.loading': 'Muat halaman autentikasi...',

  // ── Login ─────────────────────────────────────────────────────────────────
  'auth.login.eyebrow': 'KONTROL AKSES',
  'auth.login.title': 'Masuk ke DevSecOps Hub',
  'auth.login.description':
    'Cek posture RBVM, policy gate yang fail-closed, inventory SBOM supply chain, dan audit log kamu.',
  'auth.login.emailLabel': 'Email',
  'auth.login.emailPlaceholder': 'secops@company.com',
  'auth.login.passwordLabel': 'Password',
  'auth.login.passwordPlaceholder': 'Masukin password kamu',
  'auth.login.submit': 'Masuk',
  'auth.login.submitting': 'Lagi masuk...',
  'auth.login.sso.github': 'Lanjut pakai GitHub',
  'auth.login.sso.oidc': 'Lanjut pakai OIDC Enterprise',
  'auth.login.sso.hint': 'Provider SSO (GitHub / OIDC Enterprise) diatur lewat policy workspace.',
  'auth.login.needAccount': 'Belum punya akun?',
  'auth.login.checkStatus': 'Cek status registrasi',
  'auth.login.error.oauthFailed':
    'SSO-nya nggak selesai. Coba lagi, atau masuk pakai email dan password.',
  'auth.login.error.oauthStateInvalid':
    'Session autentikasi udah expired atau verifikasi state gagal. Coba ulang.',
  'auth.login.error.inviteRequired':
    'Workspace ini butuh invitation. Minta akses ke Owner workspace kamu.',
  'auth.login.error.ssoDisabled': 'Provider SSO ini belum diaktifin buat workspace kamu.',
  'auth.login.error.unreachable': 'Nggak bisa nyambung ke layanan autentikasi.',
  'auth.login.error.invalidCredentials': 'Email atau password salah.',

  // ── Register ──────────────────────────────────────────────────────────────
  'auth.register.eyebrow': 'POLICY AKSES WORKSPACE',
  'auth.register.title': 'Bikin Akun',
  'auth.register.description':
    'Bisa atau nggaknya self-registration diatur policy governance workspace.',
  'auth.register.haveAccount': 'Udah punya akun?',
  'auth.register.signInLink': 'Masuk ke console',
  'auth.register.inviteOnly.before': 'Instance DevSecOps Hub ini sekarang',
  'auth.register.inviteOnly.strong': 'invite-only',
  'auth.register.inviteOnly.after':
    '. Minta Owner workspace kirim invitation, atau masuk pakai akun yang udah ada.',
  'auth.register.backToSignIn': 'Balik ke Halaman Masuk',
  'auth.register.pending':
    'Akun udah dibuat. Cek inbox buat verifikasi email dulu sebelum masuk.',
  'auth.register.goToSignIn': 'Ke Halaman Masuk',
  'auth.register.nameLabel': 'Nama Lengkap',
  'auth.register.emailLabel': 'Email',
  'auth.register.emailPlaceholder': 'secops@company.com',
  'auth.register.passwordLabel': 'Password (min. 12 karakter)',
  'auth.register.passwordPlaceholder': 'Minimal 12 karakter',
  'auth.register.submit': 'Bikin Akun',
  'auth.register.submitting': 'Lagi bikin akun...',
  'auth.register.error.unreachable': 'Nggak bisa nyambung ke layanan autentikasi.',
  'auth.register.error.failed': 'Registrasi gagal.',

  // ── Setup ─────────────────────────────────────────────────────────────────
  'auth.setup.eyebrow': 'BOOTSTRAP AWAL',
  'auth.setup.title': 'Inisialisasi DevSecOps Hub',
  'auth.setup.description':
    'Bikin akun Owner pertama sekaligus siapin workspace keamanan default kamu.',
  'auth.setup.initialized': 'Udah pernah setup?',
  'auth.setup.signInLink': 'Masuk ke console',
  'auth.setup.nameLabel': 'Nama Lengkap',
  'auth.setup.emailLabel': 'Email',
  'auth.setup.emailPlaceholder': 'owner@company.com',
  'auth.setup.passwordLabel': 'Password (min. 12 karakter)',
  'auth.setup.passwordPlaceholder': 'Minimal 12 karakter',
  'auth.setup.workspaceLabel': 'Nama Workspace',
  'auth.setup.modeLabel': 'Mode Deployment',
  'auth.setup.mode.personal': 'Personal',
  'auth.setup.mode.team': 'Tim',
  'auth.setup.submit': 'Selesaikan Setup Awal',
  'auth.setup.submitting': 'Lagi bikin akun Owner...',
  'auth.setup.error.passwordLength': 'Password minimal 12 karakter.',
  'auth.setup.error.unreachable': 'Nggak bisa nyambung ke API control plane.',
  'auth.setup.error.failed': 'Setup gagal'
};
