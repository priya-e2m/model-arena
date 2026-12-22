from __future__ import annotations

import time
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import User
from app.services.app_rate_limit import reset_rate_limits
from app.services.auth import create_access_token, hash_password


@pytest.fixture(autouse=True)
def _reset_state(monkeypatch):
    reset_rate_limits()
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    monkeypatch.setattr(settings, "public_leaderboard", True)
    monkeypatch.setattr(settings, "trusted_proxy_count", 0)
    monkeypatch.setattr(settings, "redis_url", None)
    monkeypatch.setattr(settings, "lockout_attempts", 5)
    monkeypatch.setattr(settings, "lockout_minutes", 15)
    monkeypatch.setattr(settings, "max_request_bytes", 1048576)
    monkeypatch.setattr(settings, "max_prompt_chars", 4000)
    yield
    reset_rate_limits()


def _create_user(email: str, password: str = "StrongPass123!", role: str = "user") -> tuple[User, str]:
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            db.delete(existing)
            db.commit()
        user = User(
            email=email,
            display_name=email.split("@")[0],
            password_hash=hash_password(password),
            role=role,
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        token = create_access_token(user)
        return user, token
    finally:
        db.close()


def test_flags_off_parity():
    client = TestClient(app)
    for _ in range(10):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert "X-RateLimit-Limit" not in resp.headers


def test_auth_gate_401_body(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "jwt_secret", "a" * 32)
    client = TestClient(app)

    r1 = client.post("/api/rounds", json={"category": "coding", "custom_prompt_text": "hello"})
    assert r1.status_code == 401
    assert r1.json() == {"error": "auth_required", "message": "Please log in to continue."}

    r2 = client.post("/api/rounds/nonexistent/vote", json={"winner_response_id": "x", "evaluator_id": "e1"})
    assert r2.status_code == 401
    assert r2.json() == {"error": "auth_required", "message": "Please log in to continue."}


def test_public_leaderboard_false_requires_login(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "jwt_secret", "a" * 32)
    monkeypatch.setattr(settings, "public_leaderboard", False)
    client = TestClient(app)

    assert client.get("/api/leaderboard").status_code == 401
    assert client.get("/api/leaderboard").json() == {
        "error": "auth_required",
        "message": "Please log in to continue.",
    }
    assert client.get("/api/leaderboard/comparison").status_code == 401

    _user, token = _create_user("lb-user@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/leaderboard", headers=headers).status_code == 200
    assert client.get("/api/leaderboard/comparison", headers=headers).status_code == 200


def test_login_rate_limit_per_ip_and_per_email_and_headers(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "jwt_secret", "a" * 32)
    _create_user("rl-login@example.com", "StrongPass123!")
    client = TestClient(app)

    # 5 successful logins -> 200 with rate limit headers
    for i in range(5):
        resp = client.post(
            "/api/auth/login",
            json={"email": "rl-login@example.com", "password": "StrongPass123!"},
        )
        assert resp.status_code == 200
        assert resp.headers["X-RateLimit-Limit"] == "5"
        assert resp.headers["X-RateLimit-Remaining"] == str(4 - i)
        assert "X-RateLimit-Reset" in resp.headers

    # 6th login -> 429
    resp6 = client.post(
        "/api/auth/login",
        json={"email": "rl-login@example.com", "password": "StrongPass123!"},
    )
    assert resp6.status_code == 429
    body = resp6.json()
    assert body["error"] == "rate_limited"
    assert body["scope"] == "login"
    assert body["limit"] == 5
    assert body["window_seconds"] == 60
    assert body["retry_after_seconds"] >= 1
    assert "Retry-After" in resp6.headers
    assert resp6.headers["X-RateLimit-Remaining"] == "0"


def test_login_per_email_limit_across_ips(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "jwt_secret", "a" * 32)
    monkeypatch.setattr(settings, "trusted_proxy_count", 1)
    _create_user("rl-email@example.com", "StrongPass123!")
    client = TestClient(app)

    for i in range(5):
        resp = client.post(
            "/api/auth/login",
            json={"email": "rl-email@example.com", "password": "StrongPass123!"},
            headers={"X-Forwarded-For": f"10.0.0.{i + 1}"},
        )
        assert resp.status_code == 200

    # Different IP, same email -> still 429
    resp6 = client.post(
        "/api/auth/login",
        json={"email": "rl-email@example.com", "password": "StrongPass123!"},
        headers={"X-Forwarded-For": "10.0.0.99"},
    )
    assert resp6.status_code == 429
    assert resp6.json()["scope"] == "login"


def test_account_lockout_and_reset(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "jwt_secret", "a" * 32)
    monkeypatch.setattr(settings, "trusted_proxy_count", 1)
    _create_user("lockout@example.com", "StrongPass123!")
    client = TestClient(app)

    # 5 failed attempts from different IPs so IP limit doesn't trigger first
    for i in range(5):
        resp = client.post(
            "/api/auth/login",
            json={"email": "lockout@example.com", "password": "WrongPassword!"},
            headers={"X-Forwarded-For": f"192.168.1.{i + 1}"},
        )
        assert resp.status_code == 401

    # 6th attempt even with right password -> 429 lockout
    resp_locked = client.post(
        "/api/auth/login",
        json={"email": "lockout@example.com", "password": "StrongPass123!"},
        headers={"X-Forwarded-For": "192.168.1.99"},
    )
    assert resp_locked.status_code == 429
    assert resp_locked.json()["scope"] == "login"

    # Reset and verify successful login works
    reset_rate_limits()
    resp_ok = client.post(
        "/api/auth/login",
        json={"email": "lockout@example.com", "password": "StrongPass123!"},
        headers={"X-Forwarded-For": "192.168.1.100"},
    )
    assert resp_ok.status_code == 200


def test_register_rate_limit(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "jwt_secret", "a" * 32)
    client = TestClient(app)

    for i in range(3):
        resp = client.post(
            "/api/auth/register",
            json={"email": f"reg{i}@example.com", "password": "StrongPass123!", "display_name": f"Reg {i}"},
        )
        assert resp.status_code == 201
        assert resp.headers["X-RateLimit-Limit"] == "3"

    resp4 = client.post(
        "/api/auth/register",
        json={"email": "reg3@example.com", "password": "StrongPass123!", "display_name": "Reg 3"},
    )
    assert resp4.status_code == 429
    assert resp4.json()["scope"] == "register"
    assert resp4.json()["window_seconds"] == 3600


def test_round_and_vote_rate_limits_and_window_reset(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    client = TestClient(app)

    fake_now = [1_000_000.0]
    monkeypatch.setattr(time, "time", lambda: fake_now[0])

    with patch("app.api.routes_rounds.run_round", new_callable=AsyncMock) as mock_run:
        mock_run.side_effect = ValueError("mocked")
        for _ in range(10):
            resp = client.post("/api/rounds", json={"category": "coding", "custom_prompt_text": "hi"})
            assert resp.status_code == 400

        resp11 = client.post("/api/rounds", json={"category": "coding", "custom_prompt_text": "hi"})
        assert resp11.status_code == 429
        assert resp11.json()["scope"] == "run"
        assert resp11.headers["X-RateLimit-Limit"] == "10"

        # Advance time past 60s window -> resets
        fake_now[0] += 61.0
        resp_after = client.post("/api/rounds", json={"category": "coding", "custom_prompt_text": "hi"})
        assert resp_after.status_code == 400

    # Vote limit: 30/min
    for _ in range(30):
        resp = client.post("/api/rounds/missing-id/vote", json={"winning_response_id": "r1", "evaluator_id": "e1"})
        assert resp.status_code == 404

    resp31 = client.post("/api/rounds/missing-id/vote", json={"winning_response_id": "r1", "evaluator_id": "e1"})
    assert resp31.status_code == 429
    assert resp31.json()["scope"] == "vote"
    assert resp31.headers["X-RateLimit-Limit"] == "30"


def test_global_rate_limit(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    client = TestClient(app)

    for _ in range(120):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert resp.headers["X-RateLimit-Limit"] == "120"

    resp121 = client.get("/api/health")
    assert resp121.status_code == 429
    assert resp121.json()["scope"] == "global"


def test_xff_ignored_when_trusted_proxy_count_zero(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "trusted_proxy_count", 0)
    monkeypatch.setattr(settings, "jwt_secret", "a" * 32)
    client = TestClient(app)

    for i in range(3):
        resp = client.post(
            "/api/auth/register",
            json={"email": f"xff-{i}@example.com", "password": "StrongPass123!", "display_name": f"XFF {i}"},
            headers={"X-Forwarded-For": f"1.2.3.{i + 1}"},
        )
        assert resp.status_code == 201

    # Spoofed X-Forwarded-For still hits the same direct IP limit
    resp4 = client.post(
        "/api/auth/register",
        json={"email": "xff3@example.com", "password": "StrongPass123!", "display_name": "XFF 3"},
        headers={"X-Forwarded-For": "9.9.9.9"},
    )
    assert resp4.status_code == 429


def test_redis_fail_open(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "redis_url", "redis://127.0.0.1:6399/0")
    client = TestClient(app)

    resp = client.get("/api/health")
    assert resp.status_code == 200


def test_max_request_bytes_and_max_prompt_chars(monkeypatch):
    monkeypatch.setattr(settings, "max_request_bytes", 100)
    monkeypatch.setattr(settings, "max_prompt_chars", 10)
    client = TestClient(app)

    big_body = "x" * 200
    resp_413 = client.post(
        "/api/rounds",
        content=big_body,
        headers={"Content-Type": "application/json", "Content-Length": str(len(big_body))},
    )
    assert resp_413.status_code == 413

    resp_422 = client.post("/api/rounds", json={"category": "coding", "custom_prompt_text": "12345678901"})
    assert resp_422.status_code == 422


def test_admin_security_events_endpoint(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "jwt_secret", "a" * 32)
    _user, user_token = _create_user("normal-sec@example.com", role="user")
    _admin, admin_token = _create_user("admin-sec@example.com", role="admin")
    client = TestClient(app)

    # Non-admin -> 403
    assert client.get("/api/admin/security-events", headers={"Authorization": f"Bearer {user_token}"}).status_code == 403

    # Trigger a failed login event
    client.post("/api/auth/login", json={"email": "normal-sec@example.com", "password": "wrong"})

    # Admin -> 200 with events
    resp = client.get("/api/admin/security-events", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    events = resp.json()["events"]
    assert len(events) >= 1
    assert any(e["event_type"] == "login_failed" for e in events)
