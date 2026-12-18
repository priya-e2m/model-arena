from __future__ import annotations

import asyncio
import hashlib
import random
import time

from app.providers.base import GenerateResult, LLMProvider


class DummyProvider(LLMProvider):
    def __init__(self, *, model_key: str, display_name: str, provider: str, model_id: str,
                 price_input_per_mtok: float, price_output_per_mtok: float,
                 force_timeout: bool = False, force_error: bool = False):
        self.model_key = model_key
        self.display_name = display_name
        self.provider_name = provider
        self.model_id = model_id
        self.price_input_per_mtok = price_input_per_mtok
        self.price_output_per_mtok = price_output_per_mtok
        self.force_timeout = force_timeout
        self.force_error = force_error

    async def generate(self, *, prompt: str, system_prompt: str, temperature: float, max_tokens: int, timeout_s: float) -> GenerateResult:
        start = time.perf_counter()
        # Simulate small variable latency but keep tests fast; deterministic-ish by key+prompt.
        seed = int(hashlib.sha256(f"{self.model_key}|{prompt}".encode()).hexdigest()[:8], 16)
        rng = random.Random(seed)
        simulated_ms = 250 + rng.randint(0, 900)
        await asyncio.sleep(min(simulated_ms, 1200) / 1000.0)

        if self.force_timeout:
            # simulate hanging until caller timeout by sleeping long
            await asyncio.sleep(timeout_s + 1)
        if self.force_error:
            latency = int((time.perf_counter() - start) * 1000)
            return GenerateResult(
                text=None, latency_ms=latency, input_tokens=None, output_tokens=None,
                actual_cost=0.0, estimated_cost=None, status="error",
                error_message="Simulated provider error", model_id=self.model_id, provider=self.provider_name
            )

        latency = int((time.perf_counter() - start) * 1000)
        input_tokens = max(20, len(prompt.split()) * 2)
        output_tokens = 80 + rng.randint(0, 120)
        est = self.estimate_cost(input_tokens, output_tokens)
        text = self._make_text(prompt, rng)
        return GenerateResult(
            text=text,
            latency_ms=latency,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            actual_cost=0.0,  # free tier assumption
            estimated_cost=est,
            status="success",
            error_message=None,
            model_id=self.model_id,
            provider=self.provider_name,
        )

    def _make_text(self, prompt: str, rng: random.Random) -> str:
        p = prompt.lower()
        if "json" in p and "extract" in p:
            return '{\n  "candidate_name": "Aarav Mehta",\n  "role": "Dental Assistant",\n  "years_experience": 3,\n  "skills": ["chairside support", "sterilization", "patient intake"],\n  "availability": "Weekdays"\n}'
        if "headline" in p or "30 char" in p or "google ads" in p:
            options = ["Gentle Dental Care Today", "Smile Brighter in Dallas", "Trusted Local Dental Care"]
            return options[rng.randrange(len(options))][:30]
        if "staffing" in p or "nurses" in p or "calculation" in p:
            return "Total nurse-hours needed = 12 nurses * 8 hours = 96 nurse-hours. Each nurse works 8 hours, so nurses needed = 96 / 8 = 12 nurses per day. For 7 days with same coverage, schedule 12 nurses per shift-day (96 nurse-hours/day)."
        if "summar" in p:
            return (
                f"[{self.display_name} mock summary] Key points: the text describes the main issue, the actions taken, and the outcome. "
                "Important details are preserved while removing repetition. Recommendation/next step is stated clearly."
            )
        if "code" in p or "function" in p or "python" in p:
            return "def is_palindrome(s: str) -> bool:\n    cleaned = ''.join(ch.lower() for ch in s if ch.isalnum())\n    return cleaned == cleaned[::-1]\n\n# Time: O(n), Space: O(n)"
        if "ad copy" in p or "headline" in p or "cta" in p:
            return "Bright smiles, gentle care. Book your dental visit today and feel the difference. Call now for same-week appointments."
        return (
            f"[{self.display_name} mock answer] Based on the prompt, here is a clear, structured response. "
            "It addresses the request directly, gives a practical recommendation, and stays concise."
        )
