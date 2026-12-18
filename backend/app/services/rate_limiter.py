from __future__ import annotations

import time
from collections import deque


class ProviderRateLimiter:
    """Per-provider sliding-window RPM limiter + circuit breaker."""

    def __init__(self, rpm_limits: dict[str, int] | None = None, failure_threshold: int = 3, cooldown_s: float = 60.0) -> None:
        self.rpm_limits = rpm_limits or {"openrouter": 15, "google": 8}
        self.failure_threshold = failure_threshold
        self.cooldown_s = cooldown_s
        self._timestamps: dict[str, deque[float]] = {}
        self._failures: dict[str, int] = {}
        self._open_until: dict[str, float] = {}

    def allow(self, provider: str) -> tuple[bool, str | None]:
        now = time.monotonic()
        p = provider.lower()
        open_until = self._open_until.get(p, 0.0)
        if now < open_until:
            return False, f"Circuit breaker open for {p} ({int(open_until - now)}s remaining)"

        limit = self.rpm_limits.get(p)
        if limit is not None:
            q = self._timestamps.setdefault(p, deque())
            while q and now - q[0] >= 60.0:
                q.popleft()
            if len(q) >= limit:
                return False, f"Rate limit ({limit} RPM) reached for {p}"
            q.append(now)
        return True, None

    def record_success(self, provider: str) -> None:
        p = provider.lower()
        self._failures[p] = 0
        self._open_until.pop(p, None)

    def record_failure(self, provider: str) -> None:
        p = provider.lower()
        count = self._failures.get(p, 0) + 1
        self._failures[p] = count
        if count >= self.failure_threshold:
            self._open_until[p] = time.monotonic() + self.cooldown_s


provider_limiter = ProviderRateLimiter()
