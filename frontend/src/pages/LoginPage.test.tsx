import { describe, expect, it, vi, beforeEach } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { LoginPage } from './LoginPage';
import * as AuthContextModule from '../context/AuthContext';

describe('LoginPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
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
  });

  it('renders email, password inputs, password toggle, and submit button', () => {
    const html = renderToStaticMarkup(
      <LoginPage onSuccess={vi.fn()} onNavigate={vi.fn()} />,
    );

    expect(html).toContain('Sign in');
    expect(html).toContain('id="login-email"');
    expect(html).toContain('id="login-password"');
    expect(html).toContain('aria-label="Show password"');
    expect(html).toContain('Create one');
  });
});
