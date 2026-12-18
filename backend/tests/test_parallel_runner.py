import asyncio
import time

from app.providers.base import GenerateResult, LLMProvider
from app.services.arena_runner import run_round


class FakeProvider(LLMProvider):
    def __init__(self, key, delay=0.05, status="success", text="ok"):
        self.model_key = key
        self.display_name = key
        self.provider_name = "fake"
        self.model_id = f"model-{key}"
        self.price_input_per_mtok = 0.1
        self.price_output_per_mtok = 0.2
        self.delay = delay
        self.status = status
        self.text = text

    async def generate(self, *, prompt, system_prompt, temperature, max_tokens, timeout_s):
        await asyncio.sleep(self.delay)
        if self.status != "success":
            return GenerateResult(None, int(self.delay * 1000), None, None, 0.0, None, self.status, "boom", self.model_id, self.provider_name)
        return GenerateResult(self.text, int(self.delay * 1000), 10, 20, 0.0, self.estimate_cost(10, 20), "success", None, self.model_id, self.provider_name)


class SlowProvider(FakeProvider):
    async def generate(self, **kwargs):
        await asyncio.sleep(1.0)
        return await super().generate(**kwargs)


def test_parallel_execution_with_slow_provider(monkeypatch, db_session):
    # 3 providers each ~0.3s should finish well under sequential (0.9s) if parallel.
    providers = [FakeProvider("a", delay=0.3, text="A"), FakeProvider("b", delay=0.3, text="B"), FakeProvider("c", delay=0.3, text="C")]
    monkeypatch.setattr("app.services.arena_runner.get_configured_providers", lambda: providers)

    start = time.perf_counter()
    round_row = asyncio.run(run_round(db_session, category="reasoning", prompt_id=None, custom_prompt_text="Test prompt"))
    elapsed = time.perf_counter() - start

    assert elapsed < 0.8
    assert round_row.status == "completed"
    assert len(round_row.responses) == 3
