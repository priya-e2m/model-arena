from __future__ import annotations

import logging
import math
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from fastapi import Request, Response

from app.config import settings

logger = logging.getLogger("app.security")

_SECURITY_EVENTS: deque[dict[str, Any]] = deque(maxlen=100)
_EVENTS_LOCK = threading.Lock()


class AuthRequiredError(Exception):
    """Raised when authentication is required but no valid token was provided."""


@dataclass
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    reset_at: int
    retry_after: int
    window_seconds: int
    scope: str


class AppRateLimitError(Exception):
    """Raised when an app-level rate limit or account lockout is triggered."""

    def __init__(self, result: RateLimitResult):
        self.result = result
        super().__init__(f"Rate limit exceeded for scope={result.scope}")


def get_client_ip(request: Request) -> str:
    """Extract client IP respecting TRUSTED_PROXY_COUNT."""
    direct_ip = request.client.host if request.client else "unknown"
    if settings.trusted_proxy_count <= 0:
        return direct_ip

    xff = request.headers.get("x-forwarded-for")
    if not xff:
        return direct_ip

    ips = [part.strip() for part in xff.split(",") if part.strip()]
    if not ips:
        return direct_ip

    idx = max(0, len(ips) - settings.trusted_proxy_count)
    return ips[idx]


def log_security_event(
    event_type: str,
    *,
    ip: str | None = None,
    user_id: str | None = None,
    email: str | None = None,
    path: str | None = None,
    detail: str | None = None,
) -> None:
    """Record a structured security event without sensitive credentials."""
    event = {
        "timestamp": datetime.now(UTC).isoformat(),
        "event_type": event_type,
        "ip": ip,
        "user_id": user_id,
        "email": email,
        "path": path,
        "detail": detail,
    }
    with _EVENTS_LOCK:
        _SECURITY_EVENTS.append(event)
    logger.info("security_event=%s ip=%s user_id=%s path=%s detail=%s", event_type, ip, user_id, path, detail)


def get_security_events() -> list[dict[str, Any]]:
    """Return the last 100 security events (newest last)."""
    with _EVENTS_LOCK:
        return list(_SECURITY_EVENTS)


class _InMemoryStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._windows: dict[str, deque[float]] = {}
        self._lockouts: dict[str, tuple[int, float]] = {}

    def clear(self) -> None:
        with self._lock:
            self._windows.clear()
            self._lockouts.clear()

    def check_sliding_window(self, key: str, limit: int, window_seconds: int, scope: str) -> RateLimitResult:
        now = time.time()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._windows.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            count = len(bucket)
            if count >= limit:
                oldest = bucket[0]
                retry_after = max(1, math.ceil((oldest + window_seconds) - now))
                reset_at = int(math.ceil(oldest + window_seconds))
                return RateLimitResult(
                    allowed=False,
                    limit=limit,
                    remaining=0,
                    reset_at=reset_at,
                    retry_after=retry_after,
                    window_seconds=window_seconds,
                    scope=scope,
                )

            bucket.append(now)
            remaining = max(0, limit - len(bucket))
            oldest = bucket[0]
            reset_at = int(math.ceil(oldest + window_seconds))
            return RateLimitResult(
                allowed=True,
                limit=limit,
                remaining=remaining,
                reset_at=reset_at,
                retry_after=0,
                window_seconds=window_seconds,
                scope=scope,
            )

    def get_lockout_remaining(self, email: str) -> int:
        now = time.time()
        with self._lock:
            entry = self._lockouts.get(email)
            if not entry:
                return 0
            _count, locked_until = entry
            if locked_until > now:
                return max(1, math.ceil(locked_until - now))
            if locked_until > 0:
                self._lockouts.pop(email, None)
            return 0

    def record_failed_login(self, email: str, max_attempts: int, lockout_minutes: int) -> bool:
        now = time.time()
        with self._lock:
            count, locked_until = self._lockouts.get(email, (0, 0.0))
            if locked_until > now:
                return True
            count += 1
            if count >= max_attempts:
                self._lockouts[email] = (count, now + lockout_minutes * 60)
                return True
            self._lockouts[email] = (count, 0.0)
            return False

    def reset_lockout(self, email: str) -> None:
        with self._lock:
            self._lockouts.pop(email, None)


_memory_store = _InMemoryStore()
_redis_client: Any = None
_redis_init_attempted = False


def _get_redis_client() -> Any | None:
    global _redis_client, _redis_init_attempted
    if not settings.redis_url:
        return None
    if _redis_init_attempted:
        return _redis_client
    _redis_init_attempted = True
    try:
        import redis  # type: ignore

        _redis_client = redis.from_url(settings.redis_url, socket_connect_timeout=1.0, socket_timeout=1.0)
    except Exception as exc:
        logger.warning("Redis initialization failed, failing open: %s", exc)
        _redis_client = None
    return _redis_client


def reset_rate_limits() -> None:
    """Reset in-memory rate limit state (primarily for tests)."""
    global _redis_client, _redis_init_attempted
    _memory_store.clear()
    _redis_client = None
    _redis_init_attempted = False
    with _EVENTS_LOCK:
        _SECURITY_EVENTS.clear()


def _check_redis_sliding_window(client: Any, key: str, limit: int, window_seconds: int, scope: str) -> RateLimitResult:
    now = time.time()
    cutoff = now - window_seconds
    member = f"{now}:{time.monotonic_ns()}"
    pipe = client.pipeline()
    pipe.zremrangebyscore(key, 0, cutoff)
    pipe.zcard(key)
    pipe.zrange(key, 0, 0, withscores=True)
    _, count, oldest_items = pipe.execute()

    if count >= limit:
        oldest_score = oldest_items[0][1] if oldest_items else now
        retry_after = max(1, math.ceil((oldest_score + window_seconds) - now))
        reset_at = int(math.ceil(oldest_score + window_seconds))
        return RateLimitResult(
            allowed=False,
            limit=limit,
            remaining=0,
            reset_at=reset_at,
            retry_after=retry_after,
            window_seconds=window_seconds,
            scope=scope,
        )

    pipe2 = client.pipeline()
    pipe2.zadd(key, {member: now})
    pipe2.expire(key, window_seconds + 1)
    pipe2.execute()

    oldest_score = oldest_items[0][1] if oldest_items else now
    reset_at = int(math.ceil(oldest_score + window_seconds))
    return RateLimitResult(
        allowed=True,
        limit=limit,
        remaining=max(0, limit - (count + 1)),
        reset_at=reset_at,
        retry_after=0,
        window_seconds=window_seconds,
        scope=scope,
    )


def check_rate_limit(key: str, limit: int, window_seconds: int, scope: str) -> RateLimitResult:
    """Check a sliding-window rate limit using Redis if configured (fail-open), else in-memory."""
    if settings.redis_url:
        client = _get_redis_client()
        if client is None:
            return RateLimitResult(
                allowed=True,
                limit=limit,
                remaining=limit,
                reset_at=int(time.time()) + window_seconds,
                retry_after=0,
                window_seconds=window_seconds,
                scope=scope,
            )
        try:
            return _check_redis_sliding_window(client, f"rl:{key}", limit, window_seconds, scope)
        except Exception as exc:
            logger.warning("Redis rate limit check failed, failing open: %s", exc)
            return RateLimitResult(
                allowed=True,
                limit=limit,
                remaining=limit,
                reset_at=int(time.time()) + window_seconds,
                retry_after=0,
                window_seconds=window_seconds,
                scope=scope,
            )

    return _memory_store.check_sliding_window(key, limit, window_seconds, scope)


def apply_rate_limit_headers(response: Response, result: RateLimitResult) -> None:
    response.headers["X-RateLimit-Limit"] = str(result.limit)
    response.headers["X-RateLimit-Remaining"] = str(result.remaining)
    response.headers["X-RateLimit-Reset"] = str(result.reset_at)
    if not result.allowed:
        response.headers["Retry-After"] = str(result.retry_after)


def check_login_rate_limit(ip: str, email: str) -> RateLimitResult:
    """Enforce account lockout and 5/min per-IP + 5/min per-email limits on login."""
    lockout_remaining = _memory_store.get_lockout_remaining(email)
    if lockout_remaining > 0:
        res = RateLimitResult(
            allowed=False,
            limit=settings.lockout_attempts,
            remaining=0,
            reset_at=int(time.time()) + lockout_remaining,
            retry_after=lockout_remaining,
            window_seconds=settings.lockout_minutes * 60,
            scope="login",
        )
        log_security_event("login_lockout_blocked", ip=ip, email=email, path="/api/auth/login")
        raise AppRateLimitError(res)

    ip_res = check_rate_limit(f"login:ip:{ip}", limit=5, window_seconds=60, scope="login")
    if not ip_res.allowed:
        log_security_event("rate_limit_exceeded", ip=ip, email=email, path="/api/auth/login", detail="login_ip")
        raise AppRateLimitError(ip_res)

    email_res = check_rate_limit(f"login:email:{email}", limit=5, window_seconds=60, scope="login")
    if not email_res.allowed:
        log_security_event("rate_limit_exceeded", ip=ip, email=email, path="/api/auth/login", detail="login_email")
        raise AppRateLimitError(email_res)

    return ip_res if ip_res.remaining <= email_res.remaining else email_res


def record_failed_login(email: str, ip: str) -> None:
    locked = _memory_store.record_failed_login(email, settings.lockout_attempts, settings.lockout_minutes)
    log_security_event(
        "account_locked" if locked else "login_failed",
        ip=ip,
        email=email,
        path="/api/auth/login",
    )


def record_successful_login(email: str, ip: str, user_id: str) -> None:
    _memory_store.reset_lockout(email)
    log_security_event("login_success", ip=ip, user_id=user_id, email=email, path="/api/auth/login")


def check_register_rate_limit(ip: str) -> RateLimitResult:
    res = check_rate_limit(f"register:ip:{ip}", limit=3, window_seconds=3600, scope="register")
    if not res.allowed:
        log_security_event("rate_limit_exceeded", ip=ip, path="/api/auth/register", detail="register_ip")
        raise AppRateLimitError(res)
    return res


def check_round_rate_limit(identifier: str, ip: str) -> RateLimitResult:
    res = check_rate_limit(f"run:{identifier}", limit=10, window_seconds=60, scope="run")
    if not res.allowed:
        log_security_event("rate_limit_exceeded", ip=ip, path="/api/rounds", detail="run")
        raise AppRateLimitError(res)
    return res


def check_vote_rate_limit(identifier: str, ip: str) -> RateLimitResult:
    res = check_rate_limit(f"vote:{identifier}", limit=30, window_seconds=60, scope="vote")
    if not res.allowed:
        log_security_event("rate_limit_exceeded", ip=ip, path="/api/rounds/vote", detail="vote")
        raise AppRateLimitError(res)
    return res


def check_global_rate_limit(ip: str, path: str) -> RateLimitResult:
    res = check_rate_limit(f"global:ip:{ip}", limit=120, window_seconds=60, scope="global")
    if not res.allowed:
        log_security_event("rate_limit_exceeded", ip=ip, path=path, detail="global")
        raise AppRateLimitError(res)
    return res
