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


def test_negative_vote(client):
    create = client.post("/api/rounds", json={"category": "reasoning", "custom_prompt_text": "What is 2+2?"})
    assert create.status_code == 200
    round_id = create.json()["round_id"]

    voted = client.post(
        f"/api/rounds/{round_id}/vote",
        json={"evaluator_id": "eval-negative", "is_negative": True},
    )
    assert voted.status_code == 200
    body = voted.json()
    assert body["is_negative"] is True
    assert body["is_tie"] is False
    assert body["your_vote_response_id"] is None
    assert all(response["is_winner"] is False for response in body["responses"])
    assert "model_id" in body["responses"][0]

    duplicate = client.post(
        f"/api/rounds/{round_id}/vote",
        json={"evaluator_id": "eval-negative", "is_negative": True},
    )
    assert duplicate.status_code == 409


def test_vote_options_are_mutually_exclusive(client):
    create = client.post("/api/rounds", json={"category": "reasoning", "custom_prompt_text": "What is 2+2?"})
    round_id = create.json()["round_id"]
    winner = next(r["response_id"] for r in create.json()["responses"] if r["status"] == "success")

    assert client.post(
        f"/api/rounds/{round_id}/vote",
        json={"evaluator_id": "e1", "winning_response_id": winner, "is_negative": True},
    ).status_code == 422
    assert client.post(
        f"/api/rounds/{round_id}/vote",
        json={"evaluator_id": "e2", "is_tie": True, "is_negative": True},
    ).status_code == 422
    assert client.post(
        f"/api/rounds/{round_id}/vote",
        json={"evaluator_id": "e3"},
    ).status_code == 422
