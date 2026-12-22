import { useState } from 'react';
import type { FormEvent } from 'react';
import { AlertCircle, Clock, Eye, EyeOff, LoaderCircle } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useRateLimitCountdown } from '../hooks/useRateLimitCountdown';
import { RateLimitError, sanitizeNextPath } from '../lib/rateLimit';

interface RegisterPageProps {
  onSuccess: (nextPath?: string) => void;
  onNavigate: (path: string) => void;
}

export function RegisterPage({ onSuccess, onNavigate }: RegisterPageProps) {
  const { register } = useAuth();
  const [email, setEmail] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<{
    email?: string;
    displayName?: string;
    password?: string;
  }>({});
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
    const errors: { email?: string; displayName?: string; password?: string } = {};
    const trimmedEmail = email.trim();
    const trimmedName = displayName.trim();

    if (!trimmedEmail) {
      errors.email = 'Email is required.';
    } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      errors.email = 'Enter a valid email address.';
    }

    if (!trimmedName) {
      errors.displayName = 'Display name is required.';
    } else if (trimmedName.length < 2) {
      errors.displayName = 'Display name must be at least 2 characters.';
    }

    if (!password) {
      errors.password = 'Password is required.';
    } else if (password.length < 10) {
      errors.password = 'Password must be at least 10 characters.';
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
      await register(email.trim(), displayName.trim(), password);
      onSuccess(safeNext);
    } catch (err) {
      if (err instanceof RateLimitError) {
        startCountdown(err.retryAfterSeconds);
        setServerError('');
      } else {
        setServerError(err instanceof Error ? err.message : 'Unable to create account.');
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="auth-page">
      <div className="auth-card">
        <div className="eyebrow">ACCOUNT</div>
        <h1>Create account</h1>
        <p className="auth-subtitle">Track your blind evaluation rounds and personal stats.</p>

        {serverError && (
          <div className="auth-alert" role="alert">
            <AlertCircle size={16} />
            <span>{serverError}</span>
          </div>
        )}

        <form className="auth-form" onSubmit={handleSubmit} noValidate>
          <div className="form-field">
            <label htmlFor="register-email">Email</label>
            <input
              id="register-email"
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
            <label htmlFor="register-name">Display name</label>
            <input
              id="register-name"
              type="text"
              autoComplete="name"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="Alex Rivera"
              aria-invalid={Boolean(fieldErrors.displayName)}
              disabled={submitting}
            />
            {fieldErrors.displayName && (
              <span className="field-error">{fieldErrors.displayName}</span>
            )}
          </div>

          <div className="form-field">
            <label htmlFor="register-password">Password</label>
            <div className="password-input-wrap">
              <input
                id="register-password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 10 characters"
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
                <span>Creating account...</span>
              </>
            ) : (
              <span>Create account</span>
            )}
          </button>
        </form>

        {isLimited && (
          <div className="auth-alert rate-limit-alert" role="alert">
            <Clock size={16} />
            <span>
              {isLockout
                ? `This account is temporarily locked after repeated failed attempts. Try again in ${formattedCountdown}.`
                : `Too many registration attempts. Try again in ${formattedCountdown}.`}
            </span>
          </div>
        )}
        <div className="sr-only" role="status" aria-live="polite">
          {announcement}
        </div>

        <p className="auth-footer-link">
          Already have an account?{' '}
          <button type="button" className="text-link" onClick={() => onNavigate('/login')}>
            Sign in
          </button>
        </p>
      </div>
    </section>
  );
}
