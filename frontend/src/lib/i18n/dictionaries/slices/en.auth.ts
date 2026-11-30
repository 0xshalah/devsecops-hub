/**
 * Auth slice: public access screens (login, register, setup) plus the shared auth shell.
 */
export const authEn = {
  // ── Shared auth shell ─────────────────────────────────────────────────────
  'auth.shell.backHome': 'Back to Home',
  'auth.shell.footer.controlPlane': 'FAIL-CLOSED SECURITY CONTROL PLANE',
  'auth.shell.footer.session': 'HTTPONLY SESSIONS · ASVS V5.0',
  'auth.loading': 'Loading authentication surface...',

  // ── Login ─────────────────────────────────────────────────────────────────
  'auth.login.eyebrow': 'ACCESS CONTROL',
  'auth.login.title': 'Sign in to DevSecOps Hub',
  'auth.login.description':
    'Access your RBVM posture, fail-closed policy gates, SBOM supply-chain inventory, and audit logs.',
  'auth.login.emailLabel': 'Email',
  'auth.login.emailPlaceholder': 'secops@company.com',
  'auth.login.passwordLabel': 'Password',
  'auth.login.passwordPlaceholder': 'Enter your password',
  'auth.login.submit': 'Sign In',
  'auth.login.submitting': 'Signing in...',
  'auth.login.sso.github': 'Continue with GitHub',
  'auth.login.sso.oidc': 'Continue with Enterprise OIDC',
  'auth.login.sso.hint':
    'SSO providers (GitHub / Enterprise OIDC) are configured via workspace policy.',
  'auth.login.needAccount': 'Need an account?',
  'auth.login.checkStatus': 'Check registration status',
  'auth.login.error.oauthFailed':
    'Single sign-on could not be completed. Please try again or use email credentials.',
  'auth.login.error.oauthStateInvalid':
    'Authentication session expired or state verification failed. Please retry.',
  'auth.login.error.inviteRequired':
    'Invite required for this workspace. Ask your workspace Owner for access.',
  'auth.login.error.ssoDisabled': 'This single sign-on provider is not enabled for your workspace.',
  'auth.login.error.unreachable': 'Unable to reach authentication service.',
  'auth.login.error.invalidCredentials': 'Invalid email or password.',

  // ── Register ──────────────────────────────────────────────────────────────
  'auth.register.eyebrow': 'WORKSPACE ACCESS POLICY',
  'auth.register.title': 'Create Account',
  'auth.register.description':
    'Self-registration availability is controlled by workspace governance policy.',
  'auth.register.haveAccount': 'Already have credentials?',
  'auth.register.signInLink': 'Sign in to console',
  'auth.register.inviteOnly.before': 'This DevSecOps Hub instance is currently',
  'auth.register.inviteOnly.strong': 'invite-only',
  'auth.register.inviteOnly.after':
    '. Ask your workspace Owner to issue an invitation or sign in with an existing account.',
  'auth.register.backToSignIn': 'Back to Sign In',
  'auth.register.pending':
    'Account created. Check your inbox to verify your email address before signing in.',
  'auth.register.goToSignIn': 'Go to Sign In',
  'auth.register.nameLabel': 'Full Name',
  'auth.register.emailLabel': 'Email',
  'auth.register.emailPlaceholder': 'secops@company.com',
  'auth.register.passwordLabel': 'Password (min. 12 characters)',
  'auth.register.passwordPlaceholder': 'At least 12 characters',
  'auth.register.submit': 'Create Account',
  'auth.register.submitting': 'Creating Account...',
  'auth.register.error.unreachable': 'Unable to reach authentication service.',
  'auth.register.error.failed': 'Registration failed.',

  // ── Setup ─────────────────────────────────────────────────────────────────
  'auth.setup.eyebrow': 'INITIAL BOOTSTRAP',
  'auth.setup.title': 'Initialize DevSecOps Hub',
  'auth.setup.description':
    'Create the first Owner account and configure your default security workspace.',
  'auth.setup.initialized': 'Already initialized?',
  'auth.setup.signInLink': 'Sign in to console',
  'auth.setup.nameLabel': 'Full Name',
  'auth.setup.emailLabel': 'Email',
  'auth.setup.emailPlaceholder': 'owner@company.com',
  'auth.setup.passwordLabel': 'Password (min. 12 characters)',
  'auth.setup.passwordPlaceholder': 'At least 12 characters',
  'auth.setup.workspaceLabel': 'Workspace Name',
  'auth.setup.modeLabel': 'Deployment Mode',
  'auth.setup.mode.personal': 'Personal',
  'auth.setup.mode.team': 'Team',
  'auth.setup.submit': 'Complete Initial Setup',
  'auth.setup.submitting': 'Creating Owner Account...',
  'auth.setup.error.passwordLength': 'Password must be at least 12 characters.',
  'auth.setup.error.unreachable': 'Unable to reach control plane API.',
  'auth.setup.error.failed': 'Setup failed'
} as const;
