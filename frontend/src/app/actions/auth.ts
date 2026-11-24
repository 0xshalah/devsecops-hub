'use server';

import { getInsforgeAuthActions } from '@/lib/insforge-server';

export interface AuthActionResult {
  ok: boolean;
  error?: string;
  requireEmailVerification?: boolean;
}

export async function signInAction(input: {
  email: string;
  password: string;
}): Promise<AuthActionResult> {
  const email = input.email.trim().toLowerCase();
  if (!email || !input.password) {
    return { ok: false, error: 'Email and password are required.' };
  }

  const auth = await getInsforgeAuthActions();
  const { error } = await auth.signInWithPassword({
    email,
    password: input.password
  });

  if (error) {
    return { ok: false, error: error.message || 'Invalid email or password.' };
  }
  return { ok: true };
}

export async function signUpAction(input: {
  email: string;
  password: string;
  name?: string;
}): Promise<AuthActionResult> {
  if (process.env.NEXT_PUBLIC_ALLOW_SELF_SIGNUP !== 'true') {
    return { ok: false, error: 'Self-registration is disabled for this workspace.' };
  }

  const email = input.email.trim().toLowerCase();
  if (!email || input.password.length < 12) {
    return { ok: false, error: 'Provide a valid email and a password of at least 12 characters.' };
  }

  const auth = await getInsforgeAuthActions();
  const { data, error } = await auth.signUp({
    email,
    password: input.password,
    name: input.name?.trim() || undefined
  });

  if (error) {
    return { ok: false, error: error.message || 'Registration failed.' };
  }

  return {
    ok: true,
    requireEmailVerification: Boolean(data?.requireEmailVerification)
  };
}

export async function signOutAction(): Promise<AuthActionResult> {
  const auth = await getInsforgeAuthActions();
  await auth.signOut();
  return { ok: true };
}
