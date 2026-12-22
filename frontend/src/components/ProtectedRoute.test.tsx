import { describe, expect, it, vi, beforeEach } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { ProtectedRoute } from './ProtectedRoute';
import * as AuthContextModule from '../context/AuthContext';

describe('ProtectedRoute', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders loading state when auth is loading', () => {
    vi.spyOn(AuthContextModule, 'useAuth').mockReturnValue({
      user: null,
      accessToken: null,
      isLoading: true,
      authNotice: null,
      setAuthNotice: vi.fn(),
      login: vi.fn(),
      register: vi.fn(),
      logout: vi.fn(),
      refresh: vi.fn(),
      updateProfile: vi.fn(),
    });

    const html = renderToStaticMarkup(
      <ProtectedRoute currentPath="/me" onRedirectToLogin={vi.fn()}>
        <div>Secret Account</div>
      </ProtectedRoute>,
    );

    expect(html).toContain('Checking session...');
    expect(html).not.toContain('Secret Account');
  });

  it('renders nothing when unauthenticated', () => {
    vi.spyOn(AuthContextModule, 'useAuth').mockReturnValue({
      user: null,
      accessToken: null,
      isLoading: false,
      authNotice: null,
      setAuthNotice: vi.fn(),
      login: vi.fn(),
      register: vi.fn(),
      logout: vi.fn(),
      refresh: vi.fn(),
      updateProfile: vi.fn(),
    });

    const html = renderToStaticMarkup(
      <ProtectedRoute currentPath="/me" onRedirectToLogin={vi.fn()}>
        <div>Secret Account</div>
      </ProtectedRoute>,
    );

    expect(html).toBe('');
  });

  it('renders children when authenticated', () => {
    vi.spyOn(AuthContextModule, 'useAuth').mockReturnValue({
      user: { id: '1', email: 'a@b.com', displayName: 'Alice' },
      accessToken: 'token',
      isLoading: false,
      authNotice: null,
      setAuthNotice: vi.fn(),
      login: vi.fn(),
      register: vi.fn(),
      logout: vi.fn(),
      refresh: vi.fn(),
      updateProfile: vi.fn(),
    });

    const html = renderToStaticMarkup(
      <ProtectedRoute currentPath="/me" onRedirectToLogin={vi.fn()}>
        <div>Secret Account</div>
      </ProtectedRoute>,
    );

    expect(html).toContain('Secret Account');
  });
});
