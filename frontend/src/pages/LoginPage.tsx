import { useState } from 'react';
import type { FormEvent } from 'react';
import { AlertCircle, Clock, Eye, EyeOff, LoaderCircle } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useRateLimitCountdown } from '../hooks/useRateLimitCountdown';
import { RateLimitError, sanitizeNextPath } from '../lib/rateLimit';

interface LoginPageProps {
  onSuccess: (nextPath?: string) => void;
  onNavigate: (path: string) => void;
}

export function LoginPage({ onSuccess, onNavigate }: LoginPageProps) {
  const { login, authNotice } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<{ email?: string; password?: string }>({});
  const [serverError, setServerError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const {
    isLimited,
    isLockout,
    formattedCountdown,
    announcement,
    startCountdown,
  } = useRateLimitCountdown();

  const nextParam =
    typeof window !== 'undefined'
      ? new URLSearchParams(window.location.search).get('next')
      : null;
  const safeNext = sanitizeNextPath(nextParam, '/');

  const validate = (): boolean => {
    const errors: { email?: string; password?: string } = {};
    const trimmedEmail = email.trim();
    if (!trimmedEmail) {
      errors.email = 'Email is required.';
    } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      errors.email = 'Enter a valid email address.';
    }
    if (!password) {
      errors.password = 'Password is required.';
    }
    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setServerError('');
    if (!validate()) return;

    setSubmitting(true);
    try {
      await login(email.trim(), password);
      onSuccess(safeNext);
    } catch (err) {
      if (err instanceof RateLimitError) {
        startCountdown(err.retryAfterSeconds);
        setServerError('');
      } else {
        setServerError(err instanceof Error ? err.message : 'Unable to sign in.');
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="auth-page">
      <div className="auth-card">
        <div className="eyebrow">ACCOUNT</div>
        <h1>Sign in</h1>
        <p className="auth-subtitle">Sign in to view your evaluation history and stats.</p>

        {authNotice && !serverError && !isLimited && (
          <div className="auth-notice" role="status">
            <AlertCircle size={16} />
            <span>{authNotice}</span>
          </div>
        )}

        {serverError && (
          <div className="auth-alert" role="alert">
            <AlertCircle size={16} />
            <span>{serverError}</span>
          </div>
        )}

        <form className="auth-form" onSubmit={handleSubmit} noValidate>
          <div className="form-field">
            <label htmlFor="login-email">Email</label>
            <input
              id="login-email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              aria-invalid={Boolean(fieldErrors.email)}
              disabled={submitting}
            />
            {fieldErrors.email && <span className="field-error">{fieldErrors.email}</span>}
          </div>

          <div className="form-field">
            <label htmlFor="login-password">Password</label>
            <div className="password-input-wrap">
              <input
                id="login-password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                aria-invalid={Boolean(fieldErrors.password)}
                disabled={submitting}
              />
              <button
                type="button"
                className="password-toggle"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                disabled={submitting}
              >
                {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
            {fieldErrors.password && <span className="field-error">{fieldErrors.password}</span>}
          </div>

          <button type="submit" className="primary-button auth-submit" disabled={submitting || isLimited}>
            {submitting ? (
              <>
                <LoaderCircle size={16} className="spin" />
                <span>Signing in...</span>
              </>
            ) : (
              <span>Sign in</span>
            )}
          </button>
        </form>

        {isLimited && (
          <div className="auth-alert rate-limit-alert" role="alert">
            <Clock size={16} />
            <span>
              {isLockout
                ? `This account is temporarily locked after repeated failed attempts. Try again in ${formattedCountdown}.`
                : `Too many login attempts. Try again in ${formattedCountdown}.`}
            </span>
          </div>
        )}
        <div className="sr-only" role="status" aria-live="polite">
          {announcement}
        </div>

        <p className="auth-footer-link">
          Don&apos;t have an account?{' '}
          <button type="button" className="text-link" onClick={() => onNavigate('/register')}>
            Create one
          </button>
        </p>
      </div>
    </section>
  );
}
