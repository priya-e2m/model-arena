def test_leaderboard_aggregation_and_category_filter(client):
    # Round 1 (reasoning): model-a wins
    r1 = client.post("/api/rounds", json={"category": "reasoning", "custom_prompt_text": "2+2?"}).json()
    winner_1 = next(x["response_id"] for x in r1["responses"] if x["anonymous_label"] == "A")  # deterministic in dummy? not guaranteed; pick by label then reveal
    # vote by label-A response id
    v1 = client.post(f"/api/rounds/{r1['round_id']}/vote", json={"evaluator_id": "e1", "winning_response_id": winner_1}).json()
    winner_model_1 = next(x["model_key"] for x in v1["responses"] if x["is_winner"])

    # Round 2 (ad_copy): different round/category to test filter
    r2 = client.post("/api/rounds", json={"category": "ad_copy", "custom_prompt_text": "Write a short ad."}).json()
    winner_2 = next(x["response_id"] for x in r2["responses"] if x["anonymous_label"] == "B")
    v2 = client.post(f"/api/rounds/{r2['round_id']}/vote", json={"evaluator_id": "e1", "winning_response_id": winner_2}).json()
    winner_model_2 = next(x["model_key"] for x in v2["responses"] if x["is_winner"])

    overall = client.get("/api/leaderboard").json()
    assert "rows" in overall
    rows = {r["model_key"]: r for r in overall["rows"]}
    # all configured models appear
    assert len(rows) >= 3
    # evaluated rounds should count complete 3-model voted rounds
    assert rows[winner_model_1]["evaluated_rounds"] >= 1
    assert rows[winner_model_2]["evaluated_rounds"] >= 1
    assert rows[winner_model_1]["wins"] >= 1
    # sample size is exposed next to win rate in API payload
    assert "evaluated_rounds" in rows[winner_model_1]
    assert 0 <= rows[winner_model_1]["win_rate"] <= 1

    reasoning = client.get("/api/leaderboard?category=reasoning").json()
    r_rows = {r["model_key"]: r for r in reasoning["rows"]}
    # only reasoning round counted
    total_eval = sum(r["evaluated_rounds"] for r in reasoning["rows"])
    assert total_eval == 3  # 3 models participated in 1 evaluated round
    # winner_model_1 got the vote in reasoning round
    assert r_rows[winner_model_1]["wins"] == 1


def test_negative_vote_counts_sample_but_no_win(client):
    created = client.post("/api/rounds", json={"category": "ad_copy", "custom_prompt_text": "Write a short ad."})
    round_id = created.json()["round_id"]

    voted = client.post(f"/api/rounds/{round_id}/vote", json={"evaluator_id": "e-neg", "is_negative": True})
    assert voted.status_code == 200
    assert voted.json()["is_negative"] is True

    leaderboard = client.get("/api/leaderboard?category=ad_copy").json()
    assert leaderboard["negative_rounds"] == 1
    assert sum(row["evaluated_rounds"] for row in leaderboard["rows"]) == 3
    assert sum(row["wins"] for row in leaderboard["rows"]) == 0
