from __future__ import annotations

import asyncio
import random

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Prompt, Response, Round
from app.providers.base import GenerateResult
from app.providers.registry import get_configured_providers

SYSTEM_PROMPT = (
    "You are participating in a blind model comparison. "
    "Answer the user's prompt directly and helpfully. "
    "Do not identify yourself, do not mention your model name, provider, or internal policies. "
    "Follow the requested format and constraints exactly."
)

DEFAULT_TEMPERATURE = 0.4
DEFAULT_MAX_TOKENS = 700
LABELS = ["A", "B", "C"]


def _safe_error_message(result: GenerateResult) -> str | None:
    if result.status == "success":
        return None
    return result.error_message or "Model call failed"


async def _run_one(provider, *, prompt: str) -> GenerateResult:
    timeout_s = float(settings.provider_timeout_seconds)
    try:
        return await asyncio.wait_for(
            provider.generate(
                prompt=prompt,
                system_prompt=SYSTEM_PROMPT,
                temperature=DEFAULT_TEMPERATURE,
                max_tokens=DEFAULT_MAX_TOKENS,
                timeout_s=timeout_s,
            ),
            timeout=timeout_s,
        )
    except TimeoutError:
        return GenerateResult(
            text=None,
            latency_ms=int(timeout_s * 1000),
            input_tokens=None,
            output_tokens=None,
            actual_cost=0.0,
            estimated_cost=None,
            status="timeout",
            error_message=f"Timed out after {int(timeout_s)}s",
            model_id=getattr(provider, "model_id", None),
            provider=getattr(provider, "provider_name", None),
        )
    except Exception as e:
        return GenerateResult(
            text=None,
            latency_ms=None,
            input_tokens=None,
            output_tokens=None,
            actual_cost=0.0,
            estimated_cost=None,
            status="error",
            error_message=f"Provider error: {type(e).__name__}",
            model_id=getattr(provider, "model_id", None),
            provider=getattr(provider, "provider_name", None),
        )


async def run_round(
    db: Session, *, category: str, prompt_id: str | None, custom_prompt_text: str | None
) -> Round:
    prompt_text = (custom_prompt_text or "").strip()
    prompt_row = None
    if prompt_id:
        prompt_row = db.get(Prompt, prompt_id)
        if not prompt_row:
            raise ValueError("Prompt not found")
        if prompt_row.category != category:
            raise ValueError("Prompt category does not match selected category")
        prompt_text = prompt_row.prompt_text
    if not prompt_text:
        raise ValueError("Prompt text is required")
    if len(prompt_text) > settings.max_prompt_length:
        raise ValueError(f"Prompt is too long (max {settings.max_prompt_length} characters)")

    round_row = Round(
        prompt_id=prompt_row.id if prompt_row else None,
        custom_prompt_text=None if prompt_row else prompt_text,
        category=category,
        status="running",
    )
    db.add(round_row)
    db.flush()  # get round id

    providers = get_configured_providers()

    results = await asyncio.gather(
        *[_run_one(p, prompt=prompt_text) for p in providers], return_exceptions=True
    )

    normalized: list[tuple[object, GenerateResult]] = []
    for provider, res in zip(providers, results, strict=False):
        if isinstance(res, Exception):
            normalized.append(
                (
                    provider,
                    GenerateResult(
                        text=None,
                        latency_ms=None,
                        input_tokens=None,
                        output_tokens=None,
                        actual_cost=0.0,
                        estimated_cost=None,
                        status="error",
                        error_message=f"Provider error: {type(res).__name__}",
                        model_id=provider.model_id,
                        provider=provider.provider_name,
                    ),
                )
            )
        else:
            if res.model_id is None:
                res.model_id = provider.model_id
            if res.provider is None:
                res.provider = provider.provider_name
            normalized.append((provider, res))

    # Randomize display order per round
    order = list(range(len(normalized)))
    random.shuffle(order)

    for display_position, idx in enumerate(order, start=1):
        provider, res = normalized[idx]
        db.add(
            Response(
                round_id=round_row.id,
                model_key=provider.model_key,
                provider=provider.provider_name,
                model_id=provider.model_id,
                display_position=display_position,
                anonymous_label=LABELS[display_position - 1]
                if display_position - 1 < len(LABELS)
                else str(display_position),
                text=res.text,
                status=res.status,
                error_message=_safe_error_message(res),
                latency_ms=res.latency_ms,
                input_tokens=res.input_tokens,
                output_tokens=res.output_tokens,
                actual_cost=0.0 if res.actual_cost is None else float(res.actual_cost),
                estimated_cost=res.estimated_cost,
            )
        )

    all_failed = all(r.status != "success" for _, r in normalized)
    round_row.status = "failed" if all_failed else "completed"
    db.commit()
    db.refresh(round_row)
    return round_row
