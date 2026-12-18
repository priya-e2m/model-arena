import httpx
import pytest

from app.providers.openrouter import OpenRouterProvider


class MockAsyncClient:
    def __init__(self, handler):
        self._handler = handler
        self.calls = 0

    async def post(self, url, headers=None, json=None, timeout=None):
        self.calls += 1
        return await self._handler(self.calls, url, headers, json, timeout)


def _make_provider(handler):
    client = MockAsyncClient(handler)
    return OpenRouterProvider(
        api_key="test-key",
        model_key="openrouter-test",
        display_name="Test Model",
        model_id="test/model:free",
        vendor="TestVendor",
        price_input_per_mtok=1.0,
        price_output_per_mtok=2.0,
        timeout_seconds=10.0,
        http_client=client,  # type: ignore[arg-type]
    ), client


@pytest.mark.asyncio
async def test_openrouter_success_and_reasoning_stripped():
    async def handler(calls, url, headers, json, timeout):
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "<think>internal chain of thought</think>\nFinal answer here.",
                            "reasoning": "extra reasoning field",
                        }
                    }
                ],
                "usage": {
                    "prompt_tokens": 100,
                    "completion_tokens": 20,
                    "completion_tokens_details": {"reasoning_tokens": 30},
                },
            },
        )

    provider, _ = _make_provider(handler)
    res = await provider.generate(prompt="hi", system_prompt="sys", temperature=0.7, max_tokens=500, timeout_s=10.0)
    assert res.status == "success"
    assert res.text == "Final answer here."
    assert res.input_tokens == 100
    assert res.output_tokens == 50  # 20 + 30 reasoning tokens
    assert res.actual_cost == 0.0


@pytest.mark.asyncio
async def test_openrouter_empty_after_strip():
    async def handler(calls, url, headers, json, timeout):
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "<think>only thinking</think>   "}}]},
        )

    provider, _ = _make_provider(handler)
    res = await provider.generate(prompt="hi", system_prompt="sys", temperature=0.7, max_tokens=500, timeout_s=10.0)
    assert res.status == "error"
    assert res.error_message == "empty response after reasoning strip"


@pytest.mark.asyncio
async def test_openrouter_429_retries_then_rate_limited():
    async def handler(calls, url, headers, json, timeout):
        return httpx.Response(429, json={"error": {"message": "rate limit"}})

    provider, client = _make_provider(handler)
    res = await provider.generate(prompt="hi", system_prompt="sys", temperature=0.7, max_tokens=500, timeout_s=10.0)
    assert client.calls == 2
    assert res.status == "rate_limited"


@pytest.mark.asyncio
async def test_openrouter_401_invalid_key():
    async def handler(calls, url, headers, json, timeout):
        return httpx.Response(401, json={"error": {"message": "unauthorized"}})

    provider, client = _make_provider(handler)
    res = await provider.generate(prompt="hi", system_prompt="sys", temperature=0.7, max_tokens=500, timeout_s=10.0)
    assert client.calls == 1
    assert res.status == "invalid_key"


@pytest.mark.asyncio
async def test_openrouter_timeout():
    async def handler(calls, url, headers, json, timeout):
        raise httpx.ReadTimeout("timed out")

    provider, _ = _make_provider(handler)
    res = await provider.generate(prompt="hi", system_prompt="sys", temperature=0.7, max_tokens=500, timeout_s=10.0)
    assert res.status == "timeout"


@pytest.mark.asyncio
async def test_openrouter_200_with_error_body():
    async def handler(calls, url, headers, json, timeout):
        return httpx.Response(200, json={"error": {"message": "upstream overloaded", "code": 502}})

    provider, _ = _make_provider(handler)
    res = await provider.generate(prompt="hi", system_prompt="sys", temperature=0.7, max_tokens=500, timeout_s=10.0)
    assert res.status == "error"
    assert "upstream overloaded" in (res.error_message or "")


@pytest.mark.asyncio
async def test_openrouter_missing_usage_returns_none():
    async def handler(calls, url, headers, json, timeout):
        return httpx.Response(200, json={"choices": [{"message": {"content": "Answer without usage."}}]})

    provider, _ = _make_provider(handler)
    res = await provider.generate(prompt="hi", system_prompt="sys", temperature=0.7, max_tokens=500, timeout_s=10.0)
    assert res.status == "success"
    assert res.input_tokens is None
    assert res.output_tokens is None
    assert res.estimated_cost is None
