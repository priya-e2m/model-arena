from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class GenerateResult:
    text: str | None
    latency_ms: int | None
    input_tokens: int | None
    output_tokens: int | None
    actual_cost: float | None
    estimated_cost: float | None
    status: str  # success/timeout/rate_limited/error/invalid_key
    error_message: str | None = None
    model_id: str | None = None
    provider: str | None = None


class LLMProvider(ABC):
    provider_name: str
    model_key: str
    display_name: str
    model_id: str
    price_input_per_mtok: float
    price_output_per_mtok: float

    @abstractmethod
    async def generate(
        self,
        *,
        prompt: str,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
        timeout_s: float,
    ) -> GenerateResult:
        raise NotImplementedError

    def estimate_cost(self, input_tokens: int | None, output_tokens: int | None) -> float | None:
        if input_tokens is None or output_tokens is None:
            return None
        return (input_tokens * self.price_input_per_mtok + output_tokens * self.price_output_per_mtok) / 1_000_000
