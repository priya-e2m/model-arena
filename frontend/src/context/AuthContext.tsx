import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import { AUTH_ENABLED } from '../config/auth';
import {
  apiFetch,
  parseErrorMessage,
  resolveApiUrl,
  setInMemoryToken,
  setOnUnauthorized,
} from '../lib/api';
import type { AuthResponse, User } from '../lib/api';
import { parseRateLimitError, sanitizeNextPath } from '../lib/rateLimit';

export interface AuthContextValue {
  user: User | null;
  accessToken: string | null;
  isLoading: boolean;
  authNotice: string | null;
  setAuthNotice: (notice: string | null) => void;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, displayName: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<boolean>;
  updateProfile: (displayName: string) => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

function navigateToLogin(): void {
  if (typeof window !== 'undefined' && window.location.pathname !== '/login') {
    const current = `${window.location.pathname}${window.location.search}`;
    const safeNext = sanitizeNextPath(current, '/');
    const target = `/login?next=${encodeURIComponent(safeNext)}`;
    window.history.pushState({}, '', target);
    window.dispatchEvent(new PopStateEvent('popstate'));
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(AUTH_ENABLED);
  const [authNotice, setAuthNotice] = useState<string | null>(null);

  const clearAuth = useCallback(() => {
    setInMemoryToken(null);
    setAccessToken(null);
    setUser(null);
  }, []);

  const applyAuth = useCallback((data: AuthResponse & { access_token?: string; user: User & { display_name?: string; created_at?: string } }) => {
    const token = data.access_token ?? data.accessToken;
    setInMemoryToken(token);
    setAccessToken(token);
    setUser({
      id: data.user.id,
      email: data.user.email,
      displayName: data.user.display_name ?? data.user.displayName ?? '',
      createdAt: data.user.created_at ?? data.user.createdAt,
    });
  }, []);

  const refresh = useCallback(async (): Promise<boolean> => {
    if (!AUTH_ENABLED) {
      return false;
    }
    try {
      const res = await fetch(resolveApiUrl('/api/auth/refresh'), {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
      });
      if (!res.ok) {
        clearAuth();
        return false;
      }
      const data = (await res.json()) as AuthResponse & { access_token?: string };
      if (!(data.access_token ?? data.accessToken) || !data.user) {
        clearAuth();
        return false;
      }
      applyAuth(data);
      return true;
    } catch {
      clearAuth();
      return false;
    }
  }, [applyAuth, clearAuth]);

  useEffect(() => {
    setOnUnauthorized(() => {
      clearAuth();
      setAuthNotice('Your session expired. Please log in again.');
      navigateToLogin();
    });
    return () => setOnUnauthorized(null);
  }, [clearAuth]);

  useEffect(() => {
    if (!AUTH_ENABLED) {
      setIsLoading(false);
      return;
    }
    let active = true;
    (async () => {
      await refresh();
      if (active) {
        setIsLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [refresh]);

  const login = useCallback(
    async (email: string, password: string): Promise<void> => {
      const res = await fetch(resolveApiUrl('/api/auth/login'), {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      });
      if (res.status === 429) {
        throw await parseRateLimitError(res);
      }
      if (!res.ok) {
        throw new Error(await parseErrorMessage(res, 'Invalid email or password.'));
      }
      const data = (await res.json()) as AuthResponse;
      setAuthNotice(null);
      applyAuth(data);
    },
    [applyAuth],
  );

  const register = useCallback(
    async (email: string, displayName: string, password: string): Promise<void> => {
      const res = await fetch(resolveApiUrl('/api/auth/register'), {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, display_name: displayName, password }),
      });
      if (res.status === 429) {
        throw await parseRateLimitError(res);
      }
      if (!res.ok) {
        throw new Error(await parseErrorMessage(res, 'Registration failed.'));
      }
      const data = (await res.json()) as AuthResponse;
      setAuthNotice(null);
      applyAuth(data);
    },
    [applyAuth],
  );

  const logout = useCallback(async (): Promise<void> => {
    try {
      await fetch(resolveApiUrl('/api/auth/logout'), {
        method: 'POST',
        credentials: 'include',
      });
    } finally {
      clearAuth();
    }
  }, [clearAuth]);

  const updateProfile = useCallback(
    async (displayName: string): Promise<void> => {
      const res = await apiFetch('/api/auth/me', {
        method: 'PATCH',
        body: JSON.stringify({ display_name: displayName }),
      });
      if (!res.ok) {
        throw new Error(await parseErrorMessage(res, 'Failed to update profile.'));
      }
      const data = (await res.json()) as { user: User };
      setUser(data.user);
    },
    [],
  );

  return (
    <AuthContext.Provider
      value={{
        user,
        accessToken,
        isLoading,
        authNotice,
        setAuthNotice,
        login,
        register,
        logout,
        refresh,
        updateProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}
