import { describe, expect, it } from 'vitest';
import {
  RateLimitError,
  extractRateLimitInfo,
  formatCountdown,
  parseRateLimitError,
  sanitizeNextPath,
} from './rateLimit';

describe('rateLimit utilities', () => {
  it('parses 429 response into RateLimitError with headers and JSON body', async () => {
    const res = new Response(
      JSON.stringify({
        scope: 'auth_login',
        retry_after_seconds: 42,
        limit: 5,
        window_seconds: 60,
        message: 'Too many login attempts.',
      }),
      {
        status: 429,
        headers: {
          'Content-Type': 'application/json',
          'Retry-After': '45',
          'X-RateLimit-Limit': '5',
        },
      },
    );

    const err = await parseRateLimitError(res);
    expect(err).toBeInstanceOf(RateLimitError);
    expect(err.scope).toBe('auth_login');
    expect(err.retryAfterSeconds).toBe(45);
    expect(err.limit).toBe(5);
    expect(err.windowSeconds).toBe(60);
    expect(err.message).toBe('Too many login attempts.');
  });

  it('extracts X-RateLimit-* headers when present and returns null when absent', () => {
    const withHeaders = new Response(null, {
      headers: {
        'X-RateLimit-Limit': '10',
        'X-RateLimit-Remaining': '2',
        'X-RateLimit-Reset': '1700000000',
      },
    });
    expect(extractRateLimitInfo(withHeaders)).toEqual({
      limit: 10,
      remaining: 2,
      reset: 1700000000,
    });

    const withoutHeaders = new Response(null);
    expect(extractRateLimitInfo(withoutHeaders)).toBeNull();
  });

  it('formats countdowns as M:SS', () => {
    expect(formatCountdown(42)).toBe('0:42');
    expect(formatCountdown(65)).toBe('1:05');
    expect(formatCountdown(0)).toBe('0:00');
  });

  it('sanitizes next redirect param to prevent open redirects', () => {
    expect(sanitizeNextPath('/history')).toBe('/history');
    expect(sanitizeNextPath('/me?tab=stats')).toBe('/me?tab=stats');
    expect(sanitizeNextPath('//evil.com')).toBe('/');
    expect(sanitizeNextPath('https://evil.com')).toBe('/');
    expect(sanitizeNextPath('http://evil.com/login')).toBe('/');
    expect(sanitizeNextPath('javascript:alert(1)')).toBe('/');
    expect(sanitizeNextPath(null)).toBe('/');
  });
});
