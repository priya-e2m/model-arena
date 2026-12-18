from app.seed.seed import seed_prompts


def test_no_identity_leakage_before_vote(client, monkeypatch):
    # seed prompts so category/guidelines flow works
    seed_prompts()

    payload = {
        "category": "ad_copy",
        "custom_prompt_text": "Write a short ad for a dental clinic."
    }
    res = client.post("/api/rounds", json=payload)
    assert res.status_code == 200
    data = res.json()

    # top-level must not expose model identity/metrics
    forbidden = {"model_id", "model_name", "provider", "latency_ms", "input_tokens", "output_tokens", "actual_cost", "estimated_cost"}
    assert forbidden.isdisjoint(data.keys())

    assert len(data["responses"]) == 3
    for r in data["responses"]:
        assert forbidden.isdisjoint(r.keys())
        assert set(r.keys()) == {"response_id", "anonymous_label", "display_position", "text", "status", "error_message"}
        assert r["anonymous_label"] in {"A", "B", "C"}

    # round detail before vote also must not leak
    detail = client.get(f"/api/rounds/{data['round_id']}")
    assert detail.status_code == 200
    d = detail.json()
    assert d["my_vote_recorded"] is False
    for r in d["responses"]:
        assert forbidden.isdisjoint(r.keys())
