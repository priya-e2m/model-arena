from __future__ import annotations

import json
import random
from typing import Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import JudgeVerdict, Response, Round, Vote
from app.providers.base import GenerateResult, LLMProvider
from app.providers.openrouter import OpenRouterProvider
from app.providers.real_providers import GoogleGeminiProvider, GroqProvider

CATEGORY_GUIDELINES: dict[str, str] = {
    "coding": "Evaluate correctness, edge-case handling, code clarity, and adherence to constraints.",
    "reasoning": "Evaluate logical soundness, step-by-step accuracy, and completeness of the conclusion.",
    "summarization": "Evaluate faithfulness to source facts, conciseness, and coverage of key points.",
    "writing": "Evaluate clarity, tone, structure, and engagement for the intended audience.",
    "general": "Evaluate accuracy, helpfulness, clarity, and directness.",
}


class JudgeOutputSchema(BaseModel):
    choice: Literal["A", "B", "C", "tie", "none"]
    reasoning: str = Field(min_length=1, max_length=1000)


class DummyJudgeProvider(LLMProvider):
    def __init__(self, provider: str, model_id: str) -> None:
        self.provider_name = provider
        self.model_key = "judge-mock"
        self.display_name = f"Judge ({model_id})"
        self.model_id = model_id
        self.price_input_per_mtok = 0.10
        self.price_output_per_mtok = 0.40

    async def generate(
        self,
        *,
        prompt: str,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
        timeout_s: float,
    ) -> GenerateResult:
        payload = {
            "choice": "A",
            "reasoning": "Response A is the clearest and most accurate answer to the prompt.",
        }
        return GenerateResult(
            text=json.dumps(payload),
            latency_ms=42,
            input_tokens=120,
            output_tokens=24,
            actual_cost=None,
            estimated_cost=self.estimate_cost(120, 24),
            status="success",
            model_id=self.model_id,
            provider=self.provider_name,
        )


def get_judge_provider() -> LLMProvider:
    provider_name = settings.judge_provider.strip().lower()
    model_id = settings.judge_model.strip()
    if provider_name == "openrouter":
        return OpenRouterProvider(
            api_key=settings.openrouter_api_key,
            model_key="judge",
            display_name=f"Judge ({model_id})",
            model_id=model_id,
            timeout_seconds=settings.judge_timeout_seconds,
        )
    if provider_name == "google":
        return GoogleGeminiProvider(
            api_key=settings.google_api_key,
            model_key="judge",
            display_name=f"Judge ({model_id})",
            model_id=model_id,
            price_input_per_mtok=0.10,
            price_output_per_mtok=0.40,
        )
    if provider_name == "groq":
        return GroqProvider(
            api_key=settings.groq_api_key,
            model_key="judge",
            display_name=f"Judge ({model_id})",
            model_id=model_id,
            price_input_per_mtok=0.15,
            price_output_per_mtok=0.60,
        )
    raise ValueError(f"Unsupported judge provider: {provider_name}")


def compute_agreement(
    human_vote: Vote,
    judge_verdict: JudgeVerdict | None,
) -> Literal["same", "different", "unavailable"]:
    if judge_verdict is None or judge_verdict.status != "success" or judge_verdict.choice is None:
        return "unavailable"
    if human_vote.choice in ("tie", "none") or judge_verdict.choice in ("tie", "none"):
        return "same" if human_vote.choice == judge_verdict.choice else "different"
    return "same" if human_vote.winning_response_id == judge_verdict.winning_response_id else "different"


def _build_judge_prompt(
    prompt_text: str,
    category: str,
    ordered_pairs: list[tuple[str, Response]],
) -> tuple[str, str]:
    guidelines = CATEGORY_GUIDELINES.get(category, CATEGORY_GUIDELINES["general"])
    system_prompt = (
        "You are an impartial AI judge. Compare the anonymised candidate responses.\n"
        f"Category: {category}\n"
        f"Evaluation guidelines: {guidelines}\n"
        "Return ONLY valid JSON matching this exact schema:\n"
        '{"choice": "A"|"B"|"C"|"tie"|"none", "reasoning": "<max 2 sentences>"}\n'
        'Use "tie" if the best responses are equally good, and "none" if all responses are equally bad or unusable.'
    )
    parts = [f"Original prompt:\n{prompt_text}\n"]
    for label, resp in ordered_pairs:
        body = resp.text if resp.status == "success" and resp.text else f"[{resp.status}]"
        parts.append(f"Response {label}:\n{body}\n")
    return system_prompt, "\n".join(parts)


async def run_judge_for_round(
    db: Session,
    round_row: Round,
    prompt_text: str,
    responses: list[Response],
) -> JudgeVerdict:
    existing = db.query(JudgeVerdict).filter(JudgeVerdict.round_id == round_row.id).first()
    if existing is not None:
        return existing

    provider = get_judge_provider()
    # Randomise order again for the judge to avoid position bias, with NO model names.
    shuffled_responses = list(responses)
    random.shuffle(shuffled_responses)
    judge_labels = ["A", "B", "C"][: len(shuffled_responses)]
    ordered_pairs = list(zip(judge_labels, shuffled_responses, strict=True))
    label_to_response = {label: resp for label, resp in ordered_pairs}

    system_prompt, user_prompt = _build_judge_prompt(prompt_text, round_row.category, ordered_pairs)

    last_error: str | None = None
    last_result: GenerateResult | None = None
    parsed: JudgeOutputSchema | None = None

    for attempt in range(2):
        try:
            res = await provider.generate(
                prompt=user_prompt,
                system_prompt=system_prompt,
                temperature=0.0,
                max_tokens=1500,
                timeout_s=settings.judge_timeout_seconds,
            )
            last_result = res
            if res.status != "success" or not res.text:
                last_error = res.error_message or f"Judge provider returned status={res.status}"
                continue
            raw = res.text.strip()
            if raw.startswith("```"):
                raw = raw.strip("`").lstrip("json").strip()
            parsed = JudgeOutputSchema.model_validate_json(raw)
            last_error = None
            break
        except (ValidationError, ValueError) as exc:
            last_error = f"Invalid judge JSON (attempt {attempt + 1}): {exc}"
        except Exception as exc:
            last_error = f"Judge error (attempt {attempt + 1}): {exc}"

    if parsed is not None and last_result is not None:
        winning_response_id: str | None = None
        canonical_choice = parsed.choice
        if parsed.choice in label_to_response:
            mapped_resp = label_to_response[parsed.choice]
            winning_response_id = mapped_resp.id
            canonical_choice = mapped_resp.anonymous_label

        verdict = JudgeVerdict(
            round_id=round_row.id,
            judge_provider=last_result.provider or provider.provider_name,
            judge_model_id=last_result.model_id or provider.model_id,
            status="success",
            choice=canonical_choice,
            winning_response_id=winning_response_id,
            reasoning=parsed.reasoning,
            error_message=None,
            latency_ms=last_result.latency_ms,
            input_tokens=last_result.input_tokens,
            output_tokens=last_result.output_tokens,
            estimated_cost=last_result.estimated_cost,
        )
    else:
        verdict = JudgeVerdict(
            round_id=round_row.id,
            judge_provider=provider.provider_name,
            judge_model_id=provider.model_id,
            status="failed",
            choice=None,
            winning_response_id=None,
            reasoning=None,
            error_message=last_error or "Unknown judge failure",
            latency_ms=last_result.latency_ms if last_result else None,
            input_tokens=last_result.input_tokens if last_result else None,
            output_tokens=last_result.output_tokens if last_result else None,
            estimated_cost=last_result.estimated_cost if last_result else None,
        )

    db.add(verdict)
    db.commit()
    db.refresh(verdict)
    return verdict
