def test_duplicate_vote_prevention(client):
    create = client.post("/api/rounds", json={"category": "reasoning", "custom_prompt_text": "What is 2+2?"})
    assert create.status_code == 200
    round_data = create.json()
    round_id = round_data["round_id"]
    winner = next(r["response_id"] for r in round_data["responses"] if r["status"] == "success")

    v1 = client.post(f"/api/rounds/{round_id}/vote", json={"evaluator_id": "eval-1", "winning_response_id": winner, "is_tie": False})
    assert v1.status_code == 200
    body = v1.json()
    assert body["round_id"] == round_id
    assert body["is_tie"] is False
    # reveal contains model identity/metrics after vote
    assert "model_id" in body["responses"][0]
    assert "latency_ms" in body["responses"][0]

    v2 = client.post(f"/api/rounds/{round_id}/vote", json={"evaluator_id": "eval-1", "winning_response_id": winner, "is_tie": False})
    assert v2.status_code == 409
