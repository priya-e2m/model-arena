export interface RateLimitInfo {
  limit: number;
  remaining: number;
  reset: number | null;
}

export class RateLimitError extends Error {
  readonly scope: string;
  readonly retryAfterSeconds: number;
  readonly limit: number | null;
  readonly windowSeconds: number | null;

  constructor(params: {
    scope: string;
    retryAfterSeconds: number;
    limit: number | null;
    windowSeconds: number | null;
    message: string;
  }) {
    super(params.message);
    this.name = 'RateLimitError';
    this.scope = params.scope;
    this.retryAfterSeconds = params.retryAfterSeconds;
    this.limit = params.limit;
    this.windowSeconds = params.windowSeconds;
  }
}

function parsePositiveInt(value: string | null): number | null {
  if (!value) return null;
  const parsed = Number.parseInt(value, 10);
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : null;
}

export function extractRateLimitInfo(res: Response): RateLimitInfo | null {
  const limit = parsePositiveInt(res.headers.get('X-RateLimit-Limit'));
  const remaining = parsePositiveInt(res.headers.get('X-RateLimit-Remaining'));
  if (limit === null || remaining === null) {
    return null;
  }
  const reset = parsePositiveInt(res.headers.get('X-RateLimit-Reset'));
  return { limit, remaining, reset };
}

export async function parseRateLimitError(res: Response): Promise<RateLimitError> {
  const headerRetryAfter = parsePositiveInt(res.headers.get('Retry-After'));
  const headerLimit = parsePositiveInt(res.headers.get('X-RateLimit-Limit'));

  let body: Record<string, unknown> = {};
  try {
    const parsed = await res.json();
    if (parsed && typeof parsed === 'object') {
      body = parsed as Record<string, unknown>;
    }
  } catch {
    // Ignore non-JSON bodies
  }

  const bodyRetryAfter =
    typeof body.retry_after_seconds === 'number'
      ? body.retry_after_seconds
      : typeof body.retryAfterSeconds === 'number'
        ? body.retryAfterSeconds
        : null;

  const retryAfterSeconds = Math.max(1, headerRetryAfter ?? bodyRetryAfter ?? 60);
  const scope = typeof body.scope === 'string' && body.scope ? body.scope : 'api';
  const limit =
    typeof body.limit === 'number'
      ? body.limit
      : headerLimit;
  const windowSeconds =
    typeof body.window_seconds === 'number'
      ? body.window_seconds
      : typeof body.windowSeconds === 'number'
        ? body.windowSeconds
        : null;
  const message =
    (typeof body.message === 'string' && body.message) ||
    (typeof body.error === 'string' && body.error) ||
    'Too many requests. Please try again later.';

  return new RateLimitError({
    scope,
    retryAfterSeconds,
    limit,
    windowSeconds,
    message,
  });
}

export function formatCountdown(totalSeconds: number): string {
  const clamped = Math.max(0, Math.floor(totalSeconds));
  const minutes = Math.floor(clamped / 60);
  const seconds = clamped % 60;
  return `${minutes}:${String(seconds).padStart(2, '0')}`;
}

/**
 * Validates a `next` redirect parameter so ONLY same-site relative paths
 * starting with `/` (and not `//` or any protocol scheme) are allowed.
 */
export function sanitizeNextPath(nextParam: string | null | undefined, fallback = '/'): string {
  if (!nextParam || typeof nextParam !== 'string') {
    return fallback;
  }
  const trimmed = nextParam.trim();
  if (!trimmed.startsWith('/') || trimmed.startsWith('//') || trimmed.startsWith('/\\')) {
    return fallback;
  }
  if (/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(trimmed)) {
    return fallback;
  }
  try {
    const url = new URL(trimmed, 'http://localhost');
    if (url.origin !== 'http://localhost') {
      return fallback;
    }
    return `${url.pathname}${url.search}${url.hash}`;
  } catch {
    return fallback;
  }
}
