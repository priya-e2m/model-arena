import asyncio

from app.providers.base import GenerateResult, LLMProvider
from app.services.arena_runner import run_round


class OkProvider(LLMProvider):
    def __init__(self, key):
        self.model_key = key
        self.display_name = key
        self.provider_name = "fake"
        self.model_id = f"model-{key}"
        self.price_input_per_mtok = 0.1
        self.price_output_per_mtok = 0.2

    async def generate(self, *, prompt, system_prompt, temperature, max_tokens, timeout_s):
        await asyncio.sleep(0.01)
        return GenerateResult("ok", 10, 10, 10, 0.0, self.estimate_cost(10, 10), "success", None, self.model_id, self.provider_name)


class TimeoutProvider(OkProvider):
    async def generate(self, *, prompt, system_prompt, temperature, max_tokens, timeout_s):
        await asyncio.sleep(timeout_s + 0.2)
        return GenerateResult("late", 9999, 1, 1, 0.0, 0.0, "success", None, self.model_id, self.provider_name)


def test_one_provider_timeout_does_not_fail_round(monkeypatch, db_session):
    monkeypatch.setattr("app.config.settings.provider_timeout_seconds", 0.05)
    providers = [OkProvider("a"), TimeoutProvider("b"), OkProvider("c")]
    monkeypatch.setattr("app.services.arena_runner.get_configured_providers", lambda: providers)

    round_row = asyncio.run(run_round(db_session, category="reasoning", prompt_id=None, custom_prompt_text="Test prompt"))
    statuses = sorted([r.status for r in round_row.responses])

    assert round_row.status == "completed"
    assert "timeout" in statuses
    assert statuses.count("success") == 2
