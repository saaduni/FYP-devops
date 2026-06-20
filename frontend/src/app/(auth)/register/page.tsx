'use client';

import { useActionState, useState, useMemo } from 'react';
import Link from 'next/link';
import Image from 'next/image';
import { useRouter } from 'next/navigation';
import { Github, Check, X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '@/components/ui/card';
import { register } from '@/lib/actions/auth';

interface RegisterState {
  error?: string;
  success?: boolean;
}

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

/**
 * Password strength calculation
 * Returns a score from 0-4 and feedback
 */
function calculatePasswordStrength(password: string): {
  score: number;
  label: string;
  color: string;
  checks: { label: string; passed: boolean }[];
} {
  const checks = [
    { label: 'At least 8 characters', passed: password.length >= 8 },
    { label: 'Contains uppercase letter', passed: /[A-Z]/.test(password) },
    { label: 'Contains lowercase letter', passed: /[a-z]/.test(password) },
    { label: 'Contains number', passed: /[0-9]/.test(password) },
    { label: 'Contains special character', passed: /[^A-Za-z0-9]/.test(password) },
  ];

  const score = checks.filter(c => c.passed).length;

  const labels = ['Very weak', 'Weak', 'Fair', 'Good', 'Strong'];
  const colors = [
    'var(--status-error)',
    'var(--status-error)',
    'var(--status-warning)',
    'var(--status-info)',
    'var(--status-success)',
  ];

  return {
    score,
    label: password.length === 0 ? '' : labels[score - 1] || labels[0],
    color: password.length === 0 ? 'var(--border-default)' : colors[score - 1] || colors[0],
    checks,
  };
}

/**
 * Password strength indicator component
 */
function PasswordStrengthIndicator({ password }: { password: string }) {
  const strength = useMemo(() => calculatePasswordStrength(password), [password]);

  if (password.length === 0) return null;

  return (
    <div className="space-y-2">
      {/* Strength bar */}
      <div className="flex gap-1">
        {[1, 2, 3, 4, 5].map((level) => (
          <div
            key={level}
            className="h-1 flex-1 rounded-full transition-colors"
            style={{
              backgroundColor: level <= strength.score ? strength.color : 'var(--border-default)',
            }}
          />
        ))}
      </div>
      
      {/* Strength label */}
      <p className="text-xs" style={{ color: strength.color }}>
        {strength.label}
      </p>

      {/* Checklist */}
      <ul className="space-y-1">
        {strength.checks.map((check) => (
          <li
            key={check.label}
            className="flex items-center gap-2 text-xs"
          >
            {check.passed ? (
              <Check className="h-3 w-3 text-[var(--status-success)]" />
            ) : (
              <X className="h-3 w-3 text-[var(--text-tertiary)]" />
            )}
            <span className={check.passed ? 'text-[var(--text-secondary)]' : 'text-[var(--text-tertiary)]'}>
              {check.label}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/**
 * Register page component
 * Implements registration form with validation
 * Requirements: 2.1, 2.2, 2.3, 2.4
 */
export default function RegisterPage() {
  const router = useRouter();
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');

  // Password match validation
  const passwordsMatch = password === confirmPassword;
  const showPasswordError = confirmPassword.length > 0 && !passwordsMatch;

  // Use useActionState for form state management
  const [state, formAction, isPending] = useActionState<RegisterState, FormData>(
    async (_prevState, formData) => {
      // Client-side validation
      const pwd = formData.get('password') as string;
      const confirmPwd = formData.get('confirmPassword') as string;

      if (pwd !== confirmPwd) {
        return { error: 'Passwords do not match' };
      }

      const result = await register(formData);
      if (!result.success && result.error) {
        return { error: result.error };
      }

      // Redirect to login on success
      router.push('/login?registered=true');
      return { success: true };
    },
    {}
  );

  /**
   * Handle GitHub OAuth registration
   */
  const handleGitHubRegister = async () => {
    try {
      const response = await fetch(`${API_URL}/auth/github/authorize`);
      if (response.ok) {
        const { url } = await response.json();
        window.location.href = url;
      }
    } catch (error) {
      console.error('Failed to initiate GitHub registration:', error);
    }
  };

  return (
    <Card padding="lg">
      <CardHeader className="text-center">
        <Link href="/" className="flex items-center justify-center gap-2 mb-4">
          <Image
            src="/logo.png"
            alt="InfroAI Logo"
            width={40}
            height={40}
            className="rounded-lg"
          />
          <span className="text-2xl font-bold text-[var(--text-primary)]">InfroAI</span>
        </Link>
        <CardTitle className="text-2xl">Create an account</CardTitle>
        <CardDescription>
          Get started with DevOps AI Agent
        </CardDescription>
      </CardHeader>

      <CardContent>
        <form action={formAction} className="space-y-4">
          {/* Error message */}
          {state.error && (
            <div 
              className="p-3 rounded-md bg-[var(--status-error)]/10 border border-[var(--status-error)]/20 text-[var(--status-error)] text-sm"
              role="alert"
            >
              {state.error}
            </div>
          )}

          <Input
            label="Username"
            name="username"
            type="text"
            placeholder="johndoe"
            required
            autoComplete="username"
            disabled={isPending}
            pattern="^[a-zA-Z0-9_-]{3,50}$"
            title="3-50 characters, letters, numbers, underscores, and hyphens only"
          />

          <Input
            label="Email"
            name="email"
            type="email"
            placeholder="you@example.com"
            required
            autoComplete="email"
            disabled={isPending}
          />

          <Input
            label="Full Name (optional)"
            name="fullName"
            type="text"
            placeholder="John Doe"
            autoComplete="name"
            disabled={isPending}
          />

          <div className="space-y-2">
            <Input
              label="Password"
              name="password"
              type="password"
              placeholder="••••••••"
              required
              autoComplete="new-password"
              disabled={isPending}
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <PasswordStrengthIndicator password={password} />
          </div>

          <Input
            label="Confirm Password"
            name="confirmPassword"
            type="password"
            placeholder="••••••••"
            required
            autoComplete="new-password"
            disabled={isPending}
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            error={showPasswordError ? 'Passwords do not match' : undefined}
          />

          <Button
            type="submit"
            className="w-full auth-submit-btn"
            loading={isPending}
            disabled={isPending || showPasswordError}
          >
            Create account
          </Button>
        </form>

        <div className="relative my-6">
          <div className="absolute inset-0 flex items-center">
            <span className="w-full border-t border-[var(--border-default)]" />
          </div>
          <div className="relative flex justify-center text-xs uppercase">
            <span className="bg-[var(--background-secondary)] px-2 text-[var(--text-tertiary)]">
              Or continue with
            </span>
          </div>
        </div>

        <Button
          type="button"
          variant="secondary"
          className="w-full"
          onClick={handleGitHubRegister}
          disabled={isPending}
        >
          <Github className="mr-2 h-4 w-4" />
          Continue with GitHub
        </Button>
      </CardContent>

      <CardFooter className="justify-center">
        <p className="text-sm text-[var(--text-secondary)]">
          Already have an account?{' '}
          <Link
            href="/login"
            className="text-[var(--text-primary)] hover:underline font-medium"
          >
            Sign in
          </Link>
        </p>
      </CardFooter>
    </Card>
  );
}
