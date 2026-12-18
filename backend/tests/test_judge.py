import json

import pytest
from pydantic import ValidationError

from app.providers.base import GenerateResult, LLMProvider
from app.services.judge import JudgeOutputSchema


class SequenceJudgeProvider(LLMProvider):
    def __init__(self, responses: list[GenerateResult]) -> None:
        self.provider_name = "mock-judge"
        self.model_key = "judge-mock"
        self.display_name = "Mock Judge"
        self.model_id = "mock-judge-v1"
        self.price_input_per_mtok = 0.1
        self.price_output_per_mtok = 0.4
        self._responses = list(responses)
        self.calls = 0

    async def generate(self, *, prompt, system_prompt, temperature, max_tokens, timeout_s) -> GenerateResult:
        idx = min(self.calls, len(self._responses) - 1)
        self.calls += 1
        return self._responses[idx]


def test_judge_json_validation():
    valid = JudgeOutputSchema.model_validate_json('{"choice": "B", "reasoning": "Clear and accurate."}')
    assert valid.choice == "B"

    with pytest.raises(ValidationError):
        JudgeOutputSchema.model_validate_json('{"choice": "D", "reasoning": "Invalid choice."}')

    with pytest.raises(ValidationError):
        JudgeOutputSchema.model_validate_json("not json at all")


def test_judge_retry_on_bad_output(client, monkeypatch):
    bad = GenerateResult(
        text="not-json",
        latency_ms=10,
        input_tokens=50,
        output_tokens=10,
        actual_cost=None,
        estimated_cost=0.0001,
        status="success",
        model_id="mock-judge-v1",
        provider="mock-judge",
    )
    good = GenerateResult(
        text=json.dumps({"choice": "tie", "reasoning": "Both top answers are equally strong."}),
        latency_ms=15,
        input_tokens=50,
        output_tokens=15,
        actual_cost=None,
        estimated_cost=0.0002,
        status="success",
        model_id="mock-judge-v1",
        provider="mock-judge",
    )
    provider = SequenceJudgeProvider([bad, good])
    monkeypatch.setattr("app.services.judge.get_judge_provider", lambda: provider)

    created = client.post("/api/rounds", json={"category": "reasoning", "custom_prompt_text": "Explain P vs NP."}).json()
    round_id = created["round_id"]

    # Pre-vote GET must not expose judge data
    pre_vote = client.get(f"/api/rounds/{round_id}").json()
    assert "judge_verdict" not in pre_vote
    assert "agreement" not in pre_vote

    voted = client.post(f"/api/rounds/{round_id}/vote", json={"evaluator_id": "e1", "choice": "tie"})
    assert voted.status_code == 200
    body = voted.json()
    assert provider.calls == 2
    assert body["judge_verdict"]["status"] == "success"
    assert body["judge_verdict"]["choice"] == "tie"
    assert body["agreement"] == "same"


def test_judge_failure_does_not_block_voting(client, monkeypatch):
    bad = GenerateResult(
        text="broken output",
        latency_ms=10,
        input_tokens=50,
        output_tokens=10,
        actual_cost=None,
        estimated_cost=0.0001,
        status="success",
        model_id="mock-judge-v1",
        provider="mock-judge",
    )
    provider = SequenceJudgeProvider([bad, bad])
    monkeypatch.setattr("app.services.judge.get_judge_provider", lambda: provider)

    created = client.post("/api/rounds", json={"category": "coding", "custom_prompt_text": "Write binary search."}).json()
    round_id = created["round_id"]

    voted = client.post(f"/api/rounds/{round_id}/vote", json={"evaluator_id": "e1", "choice": "none"})
    assert voted.status_code == 200
    body = voted.json()
    assert body["choice"] == "none"
    assert body["judge_verdict"]["status"] == "failed"
    assert body["agreement"] == "unavailable"


def test_agreement_and_comparison_endpoint(client, monkeypatch):
    provider = SequenceJudgeProvider([
        GenerateResult(
            text=json.dumps({"choice": "none", "reasoning": "All responses missed the prompt."}),
            latency_ms=12,
            input_tokens=40,
            output_tokens=12,
            actual_cost=None,
            estimated_cost=0.0001,
            status="success",
            model_id="mock-judge-v1",
            provider="mock-judge",
        )
    ])
    monkeypatch.setattr("app.services.judge.get_judge_provider", lambda: provider)

    r1 = client.post("/api/rounds", json={"category": "ad_copy", "custom_prompt_text": "Draft a haiku."}).json()
    v1 = client.post(f"/api/rounds/{r1['round_id']}/vote", json={"evaluator_id": "e1", "choice": "none"})
    assert v1.status_code == 200
    assert v1.json()["agreement"] == "same"

    lb = client.get("/api/leaderboard?category=ad_copy").json()
    assert lb["negative_rounds"] == 1
    assert lb["tie_rounds"] == 0
    assert "judge_win_rate" in lb["rows"][0]

    comp = client.get("/api/leaderboard/comparison?category=ad_copy").json()
    assert comp["overall_comparable_rounds"] == 1
    assert comp["overall_agreements"] == 1
    assert comp["overall_agreement_rate"] == 1.0
    assert comp["rounds"][0]["human_pick"] == "none"
    assert comp["rounds"][0]["judge_pick"] == "none"
    assert comp["rounds"][0]["agreement"] == "same"
