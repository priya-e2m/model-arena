from __future__ import annotations

import pytest

from app.config import settings
from app.db import SessionLocal
from app.models import Response, Round, Vote


def _seed_round_with_response(
    *,
    category: str = "coding",
    model_key: str = "openrouter-nemotron-3-ultra",
    status: str = "success",
    input_tokens: int | None = 1000,
    output_tokens: int | None = 500,
    display_position: int = 1,
    anonymous_label: str = "A",
    vote_winner: bool = False,
) -> tuple[str, str]:
    with SessionLocal() as db:
        rnd = Round(category=category, status="completed")
        db.add(rnd)
        db.flush()
        resp = Response(
            round_id=rnd.id,
            model_key=model_key,
            provider="openrouter",
            model_id="nvidia/nemotron-3-ultra-550b-a55b:free",
            display_position=display_position,
            anonymous_label=anonymous_label,
            text="ok" if status == "success" else None,
            status=status,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
        db.add(resp)
        db.flush()
        if vote_winner:
            db.add(
                Vote(
                    round_id=rnd.id,
                    evaluator_id=f"eval-{rnd.id}",
                    choice=anonymous_label,
                    winning_response_id=resp.id,
                )
            )
        db.commit()
        return rnd.id, resp.id


def test_flag_off_returns_404(client, monkeypatch):
    monkeypatch.setattr(settings, "cost_simulator_enabled", False)
    res = client.get("/api/insights/cost-simulator")
    assert res.status_code == 404


def test_auth_required_when_enabled(client, monkeypatch):
    monkeypatch.setattr(settings, "cost_simulator_enabled", True)
    monkeypatch.setattr(settings, "auth_enabled", True)
    res = client.get("/api/insights/cost-simulator")
    assert res.status_code == 401


def test_validation_422s(client, monkeypatch):
    monkeypatch.setattr(settings, "cost_simulator_enabled", True)
    monkeypatch.setattr(settings, "auth_enabled", False)

    assert client.get("/api/insights/cost-simulator?requests_per_month=0").status_code == 422
    assert client.get("/api/insights/cost-simulator?requests_per_month=100000001").status_code == 422
    assert client.get("/api/insights/cost-simulator?avg_input_tokens=0").status_code == 422
    assert client.get("/api/insights/cost-simulator?avg_input_tokens=-5").status_code == 422
    assert client.get("/api/insights/cost-simulator?retry_rate=-1").status_code == 422
    assert client.get("/api/insights/cost-simulator?retry_rate=100.1").status_code == 422


def test_no_data_and_low_sample_labels(client, monkeypatch):
    monkeypatch.setattr(settings, "cost_simulator_enabled", True)
    monkeypatch.setattr(settings, "auth_enabled", False)

    # 2 successful responses for ultra -> low_sample; 0 for others -> no_data
    _seed_round_with_response(model_key="openrouter-nemotron-3-ultra", input_tokens=100, output_tokens=200)
    _seed_round_with_response(model_key="openrouter-nemotron-3-ultra", input_tokens=300, output_tokens=400)

    res = client.get("/api/insights/cost-simulator")
    assert res.status_code == 200
    data = res.json()
    by_key = {m["model_key"]: m for m in data["models"]}

    assert by_key["openrouter-nemotron-3-ultra"]["sample_size"] == 2
    assert by_key["openrouter-nemotron-3-ultra"]["data_quality"] == "low_sample"
    assert by_key["openrouter-nemotron-nano"]["sample_size"] == 0
    assert by_key["openrouter-nemotron-nano"]["data_quality"] == "no_data"


def test_failed_responses_excluded(client, monkeypatch):
    monkeypatch.setattr(settings, "cost_simulator_enabled", True)
    monkeypatch.setattr(settings, "auth_enabled", False)

    _seed_round_with_response(model_key="openrouter-nemotron-3-ultra", status="success", input_tokens=200, output_tokens=400)
    _seed_round_with_response(model_key="openrouter-nemotron-3-ultra", status="error", input_tokens=9999, output_tokens=9999)
    _seed_round_with_response(model_key="openrouter-nemotron-3-ultra", status="timeout", input_tokens=8888, output_tokens=8888)
    _seed_round_with_response(model_key="openrouter-nemotron-3-ultra", status="success", input_tokens=None, output_tokens=100)
    _seed_round_with_response(model_key="openrouter-nemotron-3-ultra", status="success", input_tokens=100, output_tokens=None)

    res = client.get("/api/insights/cost-simulator")
    assert res.status_code == 200
    by_key = {m["model_key"]: m for m in res.json()["models"]}
    ultra = by_key["openrouter-nemotron-3-ultra"]
    assert ultra["sample_size"] == 1
    assert ultra["avg_input_tokens"] == 200.0
    assert ultra["avg_output_tokens"] == 400.0


def test_formulas_p90_retry_rate_and_win_rate(client, monkeypatch):
    monkeypatch.setattr(settings, "cost_simulator_enabled", True)
    monkeypatch.setattr(settings, "auth_enabled", False)

    # 10 successful responses with output_tokens = 100, 200, ..., 1000
    for i in range(1, 11):
        _seed_round_with_response(
            category="coding",
            model_key="openrouter-nemotron-3-ultra",
            input_tokens=1000,
            output_tokens=i * 100,
            vote_winner=(i <= 6),
        )

    res = client.get(
        "/api/insights/cost-simulator?category=coding&requests_per_month=10000&retry_rate=20"
    )
    assert res.status_code == 200
    body = res.json()
    assert body["effective_requests"] == 12000.0
    assert body["price_as_of"]

    ultra = {m["model_key"]: m for m in body["models"]}["openrouter-nemotron-3-ultra"]
    assert ultra["sample_size"] == 10
    assert ultra["data_quality"] == "ok"
    assert ultra["avg_input_tokens"] == 1000.0
    assert ultra["avg_output_tokens"] == 550.0
    assert ultra["median_output_tokens"] == 550.0
    # 90th percentile of [100..1000] with linear interpolation: index 0.9 * 9 = 8.1 -> 900 + 0.1*100 = 910.0
    assert ultra["p90_output_tokens"] == pytest.approx(910.0)

    # Paid fallback for ultra is (0.80, 2.40) per 1M tokens
    assert ultra["price_input_per_mtok"] == 0.80
    assert ultra["price_output_per_mtok"] == 2.40

    expected_cpr = (1000 * 0.80 + 550 * 2.40) / 1_000_000.0
    expected_typical = 12000.0 * expected_cpr
    expected_high = 12000.0 * ((1000 * 0.80 + 910.0 * 2.40) / 1_000_000.0)

    assert ultra["cost_per_request"] == pytest.approx(expected_cpr, abs=1e-6)
    assert ultra["monthly_cost_typical"] == pytest.approx(expected_typical, abs=1e-4)
    assert ultra["monthly_cost_high"] == pytest.approx(expected_high, abs=1e-4)
    assert ultra["win_sample_size"] == 6
    assert ultra["win_rate"] == 1.0
