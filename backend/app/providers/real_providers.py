from __future__ import annotations

import time

import httpx

from app.providers.base import GenerateResult, LLMProvider


class GoogleGeminiProvider(LLMProvider):
    def __init__(self, *, model_key: str, display_name: str, model_id: str, api_key: str,
                 price_input_per_mtok: float, price_output_per_mtok: float):
        self.model_key = model_key
        self.display_name = display_name
        self.provider_name = "google"
        self.model_id = model_id
        self.api_key = api_key
        self.price_input_per_mtok = price_input_per_mtok
        self.price_output_per_mtok = price_output_per_mtok

    async def generate(self, *, prompt: str, system_prompt: str, temperature: float, max_tokens: int, timeout_s: float) -> GenerateResult:
        if not self.api_key:
            return GenerateResult(None, None, None, None, 0.0, None, "invalid_key", "Missing GOOGLE_API_KEY", self.model_id, self.provider_name)
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_id}:generateContent?key={self.api_key}"
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
        }
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=timeout_s) as client:
                resp = await client.post(url, json=payload)
            latency = int((time.perf_counter() - start) * 1000)
            if resp.status_code == 429:
                return GenerateResult(None, latency, None, None, 0.0, None, "rate_limited", f"Rate limited ({resp.status_code})", self.model_id, self.provider_name)
            if resp.status_code in (401, 403):
                return GenerateResult(None, latency, None, None, 0.0, None, "invalid_key", f"Auth error ({resp.status_code})", self.model_id, self.provider_name)
            if resp.status_code >= 400:
                return GenerateResult(None, latency, None, None, 0.0, None, "error", f"Provider error ({resp.status_code})", self.model_id, self.provider_name)
            data = resp.json()
            text = None
            try:
                text = data["candidates"][0]["content"]["parts"][0].get("text")
            except Exception:
                text = None
            usage = data.get("usageMetadata", {})
            in_tok = usage.get("promptTokenCount")
            out_tok = usage.get("candidatesTokenCount")
            est = self.estimate_cost(in_tok, out_tok)
            return GenerateResult(text, latency, in_tok, out_tok, 0.0, est, "success" if text else "error", None if text else "Empty response", self.model_id, self.provider_name)
        except httpx.TimeoutException:
            latency = int((time.perf_counter() - start) * 1000)
            return GenerateResult(None, latency, None, None, 0.0, None, "timeout", f"Timed out after {timeout_s:.0f}s", self.model_id, self.provider_name)
        except Exception as e:
            latency = int((time.perf_counter() - start) * 1000)
            return GenerateResult(None, latency, None, None, 0.0, None, "error", f"Provider error: {type(e).__name__}", self.model_id, self.provider_name)


class GroqProvider(LLMProvider):
    def __init__(self, *, model_key: str, display_name: str, model_id: str, api_key: str,
                 price_input_per_mtok: float, price_output_per_mtok: float):
        self.model_key = model_key
        self.display_name = display_name
        self.provider_name = "groq"
        self.model_id = model_id
        self.api_key = api_key
        self.price_input_per_mtok = price_input_per_mtok
        self.price_output_per_mtok = price_output_per_mtok

    async def generate(self, *, prompt: str, system_prompt: str, temperature: float, max_tokens: int, timeout_s: float) -> GenerateResult:
        api_key = self.api_key.strip()
        if not api_key:
            return GenerateResult(None, None, None, None, 0.0, None, "invalid_key", "Missing GROQ_API_KEY", self.model_id, self.provider_name)
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        payload = {
            "model": self.model_id,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=timeout_s) as client:
                resp = await client.post(url, headers=headers, json=payload)
            latency = int((time.perf_counter() - start) * 1000)
            if resp.status_code == 429:
                return GenerateResult(None, latency, None, None, 0.0, None, "rate_limited", f"Rate limited ({resp.status_code})", self.model_id, self.provider_name)
            if resp.status_code in (401, 403):
                return GenerateResult(None, latency, None, None, 0.0, None, "invalid_key", f"Auth error ({resp.status_code})", self.model_id, self.provider_name)
            if resp.status_code >= 400:
                detail = ""
                try:
                    detail = (resp.json().get("error") or {}).get("message", "")
                except Exception:
                    detail = ""
                msg = f"Provider error ({resp.status_code}): {detail}" if detail else f"Provider error ({resp.status_code})"
                return GenerateResult(None, latency, None, None, 0.0, None, "error", msg[:300], self.model_id, self.provider_name)
            data = resp.json()
            text = None
            try:
                text = data["choices"][0]["message"]["content"]
            except Exception:
                text = None
            usage = data.get("usage")
            in_tok = usage.get("prompt_tokens") if isinstance(usage, dict) else None
            out_tok = usage.get("completion_tokens") if isinstance(usage, dict) else None
            est = self.estimate_cost(in_tok, out_tok)
            return GenerateResult(text, latency, in_tok, out_tok, 0.0, est, "success" if text else "error", None if text else "Empty response", self.model_id, self.provider_name)
        except httpx.TimeoutException:
            latency = int((time.perf_counter() - start) * 1000)
            return GenerateResult(None, latency, None, None, 0.0, None, "timeout", f"Timed out after {timeout_s:.0f}s", self.model_id, self.provider_name)
        except Exception as e:
            latency = int((time.perf_counter() - start) * 1000)
            return GenerateResult(None, latency, None, None, 0.0, None, "error", f"Provider error: {type(e).__name__}", self.model_id, self.provider_name)
