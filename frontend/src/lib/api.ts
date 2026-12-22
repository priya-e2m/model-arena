import { extractRateLimitInfo } from './rateLimit';
import type { RateLimitInfo } from './rateLimit';

export interface User {
  id: string;
  email: string;
  displayName: string;
  createdAt?: string;
}

export interface AuthResponse {
  user: User;
  accessToken: string;
}

export interface UserStats {
  rounds_played: number;
  votes_cast: number;
  tie_count: number;
  none_count: number;
  preferred_model_per_category: Record<string, string>;
  average_judge_agreement: number | null;
}

export interface UserRound {
  round_id: string;
  category: string;
  prompt_text: string;
  status: string;
  created_at: string;
  my_choice: string | null;
  my_winning_model: string | null;
  judge_choice: string | null;
  agreement: string | null;
}

let inMemoryToken: string | null = null;
let onUnauthorizedHandler: (() => void) | null = null;
let refreshPromise: Promise<string | null> | null = null;
const rateLimitListeners = new Set<(info: RateLimitInfo) => void>();

export function subscribeRateLimitInfo(listener: (info: RateLimitInfo) => void): () => void {
  rateLimitListeners.add(listener);
  return () => {
    rateLimitListeners.delete(listener);
  };
}

export function notifyRateLimitInfo(res: Response): void {
  const info = extractRateLimitInfo(res);
  if (info) {
    for (const listener of rateLimitListeners) {
      listener(info);
    }
  }
}

export function setInMemoryToken(token: string | null): void {
  inMemoryToken = token;
}

export function getInMemoryToken(): string | null {
  return inMemoryToken;
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '/api').replace(/\/+$/, '');

export function resolveApiUrl(input: RequestInfo | URL): RequestInfo | URL {
  if (typeof input === 'string' && input.startsWith('/api')) {
    return `${API_BASE}${input.slice(4)}`;
  }
  return input;
}

export function setOnUnauthorized(handler: (() => void) | null): void {
  onUnauthorizedHandler = handler;
}

async function performRefresh(): Promise<string | null> {
  if (refreshPromise) {
    return refreshPromise;
  }

  refreshPromise = (async () => {
    try {
      const res = await fetch(resolveApiUrl('/api/auth/refresh'), {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
      });
      if (!res.ok) {
        setInMemoryToken(null);
        return null;
      }
      const data = (await res.json()) as { access_token?: string; accessToken?: string };
      const token = data.access_token ?? data.accessToken;
      if (!token) {
        setInMemoryToken(null);
        return null;
      }
      setInMemoryToken(token);
      return token;
    } catch {
      setInMemoryToken(null);
      return null;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

/**
 * Fetch wrapper that attaches the in-memory Bearer token and handles 401
 * by attempting a single token refresh before redirecting to /login.
 */
export async function apiFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const buildHeaders = (token: string | null): Headers => {
    const headers = new Headers(init.headers);
    if (token) {
      headers.set('Authorization', `Bearer ${token}`);
    }
    if (!headers.has('Content-Type') && init.body && typeof init.body === 'string') {
      headers.set('Content-Type', 'application/json');
    }
    return headers;
  };

  const target = resolveApiUrl(input);
  const response = await fetch(target, {
    ...init,
    credentials: init.credentials ?? 'include',
    headers: buildHeaders(inMemoryToken),
  });
  notifyRateLimitInfo(response);

  if (response.status !== 401) {
    return response;
  }

  const newToken = await performRefresh();
  if (!newToken) {
    if (onUnauthorizedHandler) {
      onUnauthorizedHandler();
    } else if (typeof window !== 'undefined' && window.location.pathname !== '/login') {
      window.history.pushState({}, '', '/login');
      window.dispatchEvent(new PopStateEvent('popstate'));
    }
    return response;
  }

  const retryResponse = await fetch(target, {
    ...init,
    credentials: init.credentials ?? 'include',
    headers: buildHeaders(newToken),
  });
  notifyRateLimitInfo(retryResponse);
  return retryResponse;
}

export async function parseErrorMessage(res: Response, fallback: string): Promise<string> {
  try {
    const data = (await res.json()) as { error?: string; message?: string };
    return data.error || data.message || fallback;
  } catch {
    return fallback;
  }
}
