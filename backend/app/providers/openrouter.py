from __future__ import annotations

import asyncio
import json
import re
import time

import httpx

from app.config import settings
from app.providers.base import GenerateResult, LLMProvider

_THINK_RE = re.compile(r"<think>.*?</think>", flags=re.IGNORECASE | re.DOTALL)


def strip_reasoning(text: str | None) -> str:
    if not text:
        return ""
    return _THINK_RE.sub("", text).strip()


class OpenRouterProvider(LLMProvider):
    provider_name = "openrouter"

    def __init__(
        self,
        *,
        api_key: str,
        model_key: str,
        display_name: str,
        model_id: str,
        vendor: str | None = None,
        price_input_per_mtok: float = 0.0,
        price_output_per_mtok: float = 0.0,
        timeout_seconds: float = 30.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key = api_key
        self.model_key = model_key
        self.display_name = display_name
        self.model_id = model_id
        self.vendor = vendor
        self.price_input_per_mtok = price_input_per_mtok
        self.price_output_per_mtok = price_output_per_mtok
        self.timeout_seconds = timeout_seconds
        self._http_client = http_client

    async def generate(
        self,
        *,
        prompt: str,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
        timeout_s: float,
    ) -> GenerateResult:
        if not self.api_key:
            return GenerateResult(
                text=None,
                latency_ms=0,
                input_tokens=None,
                output_tokens=None,
                actual_cost=0.0,
                estimated_cost=None,
                status="invalid_key",
                error_message="OPENROUTER_API_KEY is missing",
                model_id=self.model_id,
                provider=self.provider_name,
            )

        effective_timeout = self.timeout_seconds or timeout_s
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-Title": settings.openrouter_x_title or "Model Arena",
        }
        if settings.openrouter_http_referer:
            headers["HTTP-Referer"] = settings.openrouter_http_referer

        payload: dict = {
            "model": self.model_id,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "temperature": temperature,
            "max_tokens": min(max_tokens, 4000),
        }
        try:
            reasoning_cfg = json.loads(settings.openrouter_reasoning_json)
            if isinstance(reasoning_cfg, dict) and reasoning_cfg:
                payload["reasoning"] = reasoning_cfg
        except Exception:
            pass

        start = time.monotonic()
        last_status = "error"
        last_error = "Unknown error"

        for attempt in range(2):
            elapsed = time.monotonic() - start
            remaining = effective_timeout - elapsed
            if remaining <= 0:
                return GenerateResult(
                    text=None,
                    latency_ms=int((time.monotonic() - start) * 1000),
                    input_tokens=None,
                    output_tokens=None,
                    actual_cost=0.0,
                    estimated_cost=None,
                    status="timeout",
                    error_message=f"Timed out after {effective_timeout}s",
                    model_id=self.model_id,
                    provider=self.provider_name,
                )

            try:
                if self._http_client is not None:
                    resp = await self._http_client.post(
                        "https://openrouter.ai/api/v1/chat/completions",
                        headers=headers,
                        json=payload,
                        timeout=remaining,
                    )
                else:
                    async with httpx.AsyncClient(timeout=remaining) as client:
                        resp = await client.post(
                            "https://openrouter.ai/api/v1/chat/completions",
                            headers=headers,
                            json=payload,
                        )
            except httpx.TimeoutException:
                return GenerateResult(
                    text=None,
                    latency_ms=int((time.monotonic() - start) * 1000),
                    input_tokens=None,
                    output_tokens=None,
                    actual_cost=0.0,
                    estimated_cost=None,
                    status="timeout",
                    error_message=f"Request timed out after {effective_timeout}s",
                    model_id=self.model_id,
                    provider=self.provider_name,
                )
            except httpx.HTTPError as exc:
                return GenerateResult(
                    text=None,
                    latency_ms=int((time.monotonic() - start) * 1000),
                    input_tokens=None,
                    output_tokens=None,
                    actual_cost=0.0,
                    estimated_cost=None,
                    status="error",
                    error_message=f"Network error: {exc}",
                    model_id=self.model_id,
                    provider=self.provider_name,
                )

            latency_ms = int((time.monotonic() - start) * 1000)

            if resp.status_code in (401, 403):
                return GenerateResult(
                    text=None,
                    latency_ms=latency_ms,
                    input_tokens=None,
                    output_tokens=None,
                    actual_cost=0.0,
                    estimated_cost=None,
                    status="invalid_key",
                    error_message=f"OpenRouter auth error ({resp.status_code})",
                    model_id=self.model_id,
                    provider=self.provider_name,
                )

            if resp.status_code == 429 or resp.status_code >= 500:
                last_status = "rate_limited" if resp.status_code == 429 else "error"
                last_error = f"OpenRouter HTTP {resp.status_code}"
                backoff = 0.5
                if attempt == 0 and (time.monotonic() - start + backoff) < effective_timeout:
                    await asyncio.sleep(backoff)
                    continue
                return GenerateResult(
                    text=None,
                    latency_ms=latency_ms,
                    input_tokens=None,
                    output_tokens=None,
                    actual_cost=0.0,
                    estimated_cost=None,
                    status=last_status,
                    error_message=last_error,
                    model_id=self.model_id,
                    provider=self.provider_name,
                )

            if resp.status_code >= 400:
                return GenerateResult(
                    text=None,
                    latency_ms=latency_ms,
                    input_tokens=None,
                    output_tokens=None,
                    actual_cost=0.0,
                    estimated_cost=None,
                    status="error",
                    error_message=f"OpenRouter HTTP {resp.status_code}",
                    model_id=self.model_id,
                    provider=self.provider_name,
                )

            data = resp.json()
            if isinstance(data, dict) and data.get("error"):
                err = data["error"]
                msg = err.get("message") if isinstance(err, dict) else str(err)
                return GenerateResult(
                    text=None,
                    latency_ms=latency_ms,
                    input_tokens=None,
                    output_tokens=None,
                    actual_cost=0.0,
                    estimated_cost=None,
                    status="error",
                    error_message=f"OpenRouter error: {msg}",
                    model_id=self.model_id,
                    provider=self.provider_name,
                )

            choices = data.get("choices") or []
            message = choices[0].get("message", {}) if choices else {}
            raw_content = message.get("content")
            cleaned = strip_reasoning(raw_content)

            usage = data.get("usage")
            input_tokens: int | None = None
            output_tokens: int | None = None
            if isinstance(usage, dict):
                input_tokens = usage.get("prompt_tokens")
                comp = usage.get("completion_tokens")
                details = usage.get("completion_tokens_details") or {}
                reasoning_toks = details.get("reasoning_tokens") if isinstance(details, dict) else None
                if comp is not None:
                    output_tokens = comp + (reasoning_toks or 0)

            est_cost = self.estimate_cost(input_tokens, output_tokens)

            if not cleaned:
                return GenerateResult(
                    text=None,
                    latency_ms=latency_ms,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    actual_cost=0.0,
                    estimated_cost=est_cost,
                    status="error",
                    error_message="empty response after reasoning strip",
                    model_id=self.model_id,
                    provider=self.provider_name,
                )

            return GenerateResult(
                text=cleaned,
                latency_ms=latency_ms,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                actual_cost=0.0,
                estimated_cost=est_cost,
                status="success",
                model_id=self.model_id,
                provider=self.provider_name,
            )

        return GenerateResult(
            text=None,
            latency_ms=int((time.monotonic() - start) * 1000),
            input_tokens=None,
            output_tokens=None,
            actual_cost=0.0,
            estimated_cost=None,
            status=last_status,
            error_message=last_error,
            model_id=self.model_id,
            provider=self.provider_name,
        )
