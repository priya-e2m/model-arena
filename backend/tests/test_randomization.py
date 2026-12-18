import asyncio

from app.providers.base import GenerateResult, LLMProvider
from app.services.arena_runner import run_round


class P(LLMProvider):
    def __init__(self, key):
        self.model_key = key
        self.display_name = key
        self.provider_name = "fake"
        self.model_id = f"model-{key}"
        self.price_input_per_mtok = 0.1
        self.price_output_per_mtok = 0.2
    async def generate(self, *, prompt, system_prompt, temperature, max_tokens, timeout_s):
        return GenerateResult(text=f"text-{self.model_key}", latency_ms=10, input_tokens=10, output_tokens=10, actual_cost=0.0, estimated_cost=0.0, status="success", model_id=self.model_id, provider=self.provider_name)


def test_randomization_changes_display_order(monkeypatch, db_session):
    providers = [P("m1"), P("m2"), P("m3")]
    monkeypatch.setattr("app.services.arena_runner.get_configured_providers", lambda: providers)

    # First call: reverse order
    monkeypatch.setattr("app.services.arena_runner.random.shuffle", lambda xs: xs.reverse())
    r1 = asyncio.run(run_round(db_session, category="reasoning", prompt_id=None, custom_prompt_text="Prompt A"))
    db_session.refresh(r1)
    rows1 = sorted(r1.responses, key=lambda x: x.display_position)
    order1 = [(r.anonymous_label, r.model_key) for r in rows1]

    # Second call: keep original order
    monkeypatch.setattr("app.services.arena_runner.random.shuffle", lambda xs: None)
    r2 = asyncio.run(run_round(db_session, category="reasoning", prompt_id=None, custom_prompt_text="Prompt B"))
    db_session.refresh(r2)
    rows2 = sorted(r2.responses, key=lambda x: x.display_position)
    order2 = [(r.anonymous_label, r.model_key) for r in rows2]

    assert order1 != order2
    assert [o[0] for o in order1] == ["A", "B", "C"]
    assert [o[0] for o in order2] == ["A", "B", "C"]
