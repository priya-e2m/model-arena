from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.db import Base, get_db
from app.main import app
from app.models import Prompt, Response as ModelResponse, Round, User, Vote
from app.services.auth import auth_rate_limiter, hash_password


def _make_client():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    return client, TestingSessionLocal, engine


@pytest.fixture(autouse=True)
def _reset_auth_state(monkeypatch):
    auth_rate_limiter.reset()
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "jwt_secret", "test-secret-key-at-least-32-characters-long!!")
    monkeypatch.setattr(settings, "access_token_minutes", 15)
    monkeypatch.setattr(settings, "refresh_token_days", 7)
    monkeypatch.setattr(settings, "cookie_secure", False)
    yield
    app.dependency_overrides.clear()
    auth_rate_limiter.reset()


def _register_and_login(client: TestClient, email: str, password: str = "StrongPass123!", name: str = "Tester"):
    r = client.post("/api/auth/register", json={"email": email, "password": password, "display_name": name})
    assert r.status_code == 201, r.text
    return r.json()


def test_register_login_refresh_logout_flow():
    client, _, _ = _make_client()
    reg = _register_and_login(client, "Alice@Example.com", name="Alice")
    assert reg["user"]["email"] == "alice@example.com"
    assert "password_hash" not in reg["user"]
    token1 = reg["access_token"]

    # /me works with Bearer token
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token1}"})
    assert me.status_code == 200
    assert me.json()["display_name"] == "Alice"

    # PATCH /me updates display_name
    patch = client.patch(
        "/api/auth/me",
        json={"display_name": "Alice Updated"},
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert patch.status_code == 200
    assert patch.json()["display_name"] == "Alice Updated"

    # Refresh rotates token
    ref = client.post("/api/auth/refresh")
    assert ref.status_code == 200
    token2 = ref.json()["access_token"]
    assert token2

    # Logout revokes refresh token
    out = client.post("/api/auth/logout")
    assert out.status_code == 200
    ref2 = client.post("/api/auth/refresh")
    assert ref2.status_code == 401


def test_wrong_password_and_duplicate_email():
    client, _, _ = _make_client()
    _register_and_login(client, "bob@example.com")

    dup = client.post(
        "/api/auth/register",
        json={"email": "BOB@example.com", "password": "StrongPass123!", "display_name": "Bob2"},
    )
    assert dup.status_code == 409

    bad = client.post("/api/auth/login", json={"email": "bob@example.com", "password": "WrongPassword!"})
    assert bad.status_code == 401
    assert bad.json()["detail"] == "Invalid email or password"

    unknown = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "WrongPassword!"})
    assert unknown.status_code == 401
    assert unknown.json()["detail"] == "Invalid email or password"


def test_expired_tampered_and_inactive_user_tokens():
    client, SessionLocal, _ = _make_client()
    reg = _register_and_login(client, "carol@example.com")
    user_id = reg["user"]["id"]

    # Expired token
    expired = jwt.encode(
        {
            "sub": user_id,
            "role": "user",
            "iat": int((datetime.now(UTC) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(UTC) - timedelta(hours=1)).timestamp()),
            "jti": "expired-jti",
        },
        settings.jwt_secret,
        algorithm="HS256",
    )
    r_exp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert r_exp.status_code == 401

    # Tampered token
    r_tamp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {reg['access_token']}tampered"})
    assert r_tamp.status_code == 401

    # Inactive user
    db = SessionLocal()
    try:
        u = db.get(User, user_id)
        u.is_active = False
        db.commit()
    finally:
        db.close()

    r_inact = client.get("/api/auth/me", headers={"Authorization": f"Bearer {reg['access_token']}"})
    assert r_inact.status_code == 401


def test_auth_rate_limiting():
    client, _, _ = _make_client()
    for _ in range(5):
        r = client.post("/api/auth/login", json={"email": "ratelimit@example.com", "password": "WrongPassword!"})
        assert r.status_code == 401

    r6 = client.post("/api/auth/login", json={"email": "ratelimit@example.com", "password": "WrongPassword!"})
    assert r6.status_code == 429


def test_change_password_revokes_refresh_tokens():
    client, _, _ = _make_client()
    reg = _register_and_login(client, "dave@example.com", password="OldPassword123!")
    token = reg["access_token"]

    cp = client.post(
        "/api/auth/change-password",
        json={"current_password": "OldPassword123!", "new_password": "NewPassword456!"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert cp.status_code == 200

    # Refresh token should now be revoked
    assert client.post("/api/auth/refresh").status_code == 401

    # Login with new password works
    login_new = client.post("/api/auth/login", json={"email": "dave@example.com", "password": "NewPassword456!"})
    assert login_new.status_code == 200


def test_user_isolation_and_duplicate_vote_prevention():
    client, SessionLocal, _ = _make_client()
    u1 = _register_and_login(client, "u1@example.com", name="User 1")
    u2 = _register_and_login(client, "u2@example.com", name="User 2")

    db = SessionLocal()
    try:
        rnd = Round(
            user_id=u1["user"]["id"],
            category="coding",
            custom_prompt_text="Write a function",
            status="completed",
        )
        db.add(rnd)
        db.flush()
        resp_a = ModelResponse(
            round_id=rnd.id,
            model_key="m1",
            provider="openrouter",
            model_id="m1",
            display_position=1,
            anonymous_label="A",
            text="def f(): pass",
            status="success",
        )
        resp_b = ModelResponse(
            round_id=rnd.id,
            model_key="m2",
            provider="openrouter",
            model_id="m2",
            display_position=2,
            anonymous_label="B",
            text="def g(): pass",
            status="success",
        )
        db.add_all([resp_a, resp_b])
        db.commit()
        round_id = rnd.id
        resp_a_id = resp_a.id
    finally:
        db.close()

    # User 2 cannot read User 1's round (404, not 403)
    r_other = client.get(f"/api/rounds/{round_id}", headers={"Authorization": f"Bearer {u2['access_token']}"})
    assert r_other.status_code == 404

    # User 1 can read and vote once
    r_own = client.get(f"/api/rounds/{round_id}", headers={"Authorization": f"Bearer {u1['access_token']}"})
    assert r_own.status_code == 200

    v1 = client.post(
        f"/api/rounds/{round_id}/vote",
        json={"evaluator_id": "ignored-client-id", "choice": "A", "winning_response_id": resp_a_id},
        headers={"Authorization": f"Bearer {u1['access_token']}"},
    )
    assert v1.status_code == 200

    # Duplicate vote by same user (even with different evaluator_id) is rejected with 409
    v2 = client.post(
        f"/api/rounds/{round_id}/vote",
        json={"evaluator_id": "different-client-id", "choice": "B"},
        headers={"Authorization": f"Bearer {u1['access_token']}"},
    )
    assert v2.status_code == 409

    # /api/me/rounds and /api/me/stats return User 1's data
    me_rounds = client.get("/api/me/rounds", headers={"Authorization": f"Bearer {u1['access_token']}"})
    assert me_rounds.status_code == 200
    assert len(me_rounds.json()) == 1
    assert me_rounds.json()[0]["my_choice"] == "A"

    me_stats = client.get("/api/me/stats", headers={"Authorization": f"Bearer {u1['access_token']}"})
    assert me_stats.status_code == 200
    assert me_stats.json()["rounds_played"] == 1
    assert me_stats.json()["votes_cast"] == 1


def test_auth_disabled_parity(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", False)
    client, _, _ = _make_client()
    # Public & round endpoints work without token when AUTH_ENABLED=false
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/rounds").status_code == 200


def test_startup_fails_without_valid_jwt_secret(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "jwt_secret", "too-short")
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        settings.validate_auth_config()


def test_alembic_upgrade_and_downgrade_with_existing_data(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "migration_test.db"
    db_url = f"sqlite:///{db_path}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    backend_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    # Upgrade to 0005 first and insert existing data
    command.upgrade(cfg, "0005_response_vendor")
    eng = create_engine(db_url)
    with eng.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO rounds (id, category, status, is_demo, created_at) "
                "VALUES ('r1', 'coding', 'completed', 0, '2026-01-01T00:00:00Z')"
            )
        )

    # Upgrade to head (0006_jwt_auth)
    command.upgrade(cfg, "head")
    insp = inspect(eng)
    assert "users" in insp.get_table_names()
    assert "refresh_tokens" in insp.get_table_names()
    round_cols = {c["name"] for c in insp.get_columns("rounds")}
    assert "user_id" in round_cols

    # Existing row still intact with NULL user_id
    with eng.connect() as conn:
        row = conn.execute(text("SELECT id, user_id FROM rounds WHERE id = 'r1'")).fetchone()
        assert row is not None
        assert row[1] is None

    # Downgrade back to 0005
    command.downgrade(cfg, "0005_response_vendor")
    insp2 = inspect(eng)
    assert "users" not in insp2.get_table_names()
    assert "refresh_tokens" not in insp2.get_table_names()
    round_cols2 = {c["name"] for c in insp2.get_columns("rounds")}
    assert "user_id" not in round_cols2
