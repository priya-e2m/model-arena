from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.db import get_db
from app.models import JudgeVerdict, Round, User, Vote
from app.providers.registry import get_configured_providers
from app.schemas import (
    AnonResponseOut,
    JudgeVerdictOut,
    RevealedResponseOut,
    RoundCreate,
    RoundCreatedOut,
    RoundHistoryOut,
    VoteCreate,
    VoteResultOut,
)
from app.services.app_rate_limit import (
    AuthRequiredError,
    apply_rate_limit_headers,
    check_round_rate_limit,
    check_vote_rate_limit,
    get_client_ip,
)
from app.services.arena_runner import SYSTEM_PROMPT, run_round
from app.services.auth import get_optional_user
from app.services.judge import compute_agreement, run_judge_for_round

router = APIRouter(tags=["rounds"])


def _require_user_if_enabled(user: User | None = Depends(get_optional_user)) -> User | None:
    if settings.auth_enabled and user is None:
        raise AuthRequiredError()
    return user


def _prompt_text_for_round(round_row: Round) -> str:
    if round_row.prompt:
        return round_row.prompt.prompt_text
    return round_row.custom_prompt_text or ""


def _guidelines_for_round(round_row: Round) -> str:
    if round_row.prompt:
        return round_row.prompt.evaluation_guidelines
    defaults = {
        "ad_copy": "Creativity, relevance, clear CTA, and character-limit compliance.",
        "summarization": "Accuracy, completeness, and conciseness.",
        "data_extraction": "Correct fields, valid JSON, and no invented data.",
        "coding": "Correctness, readability, and efficiency.",
        "reasoning": "Logical consistency and correct final answer.",
    }
    return defaults.get(round_row.category, "Evaluate which answer best solves the prompt.")


@router.post("/rounds", response_model=RoundCreatedOut)
async def create_round(
    payload: RoundCreate,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(_require_user_if_enabled),
):
    if payload.custom_prompt_text and len(payload.custom_prompt_text) > settings.max_prompt_chars:
        raise HTTPException(
            status_code=422,
            detail=f"Prompt exceeds maximum length of {settings.max_prompt_chars} characters.",
        )
    if settings.rate_limit_enabled:
        ip = get_client_ip(request)
        identifier = f"user:{current_user.id}" if current_user else f"ip:{ip}"
        rl = check_round_rate_limit(identifier, ip)
        apply_rate_limit_headers(response, rl)
    try:
        round_row = await run_round(
            db,
            category=payload.category,
            prompt_id=payload.prompt_id,
            custom_prompt_text=payload.custom_prompt_text,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    if current_user is not None:
        round_row.user_id = current_user.id
        db.commit()

    # reload with relations
    round_row = db.execute(
        select(Round).options(joinedload(Round.prompt), joinedload(Round.responses)).where(Round.id == round_row.id)
    ).unique().scalar_one()
    responses = sorted(round_row.responses, key=lambda r: r.display_position)
    all_failed = all(r.status != "success" for r in responses)
    return RoundCreatedOut(
        round_id=round_row.id,
        category=round_row.category,  # type: ignore
        prompt_text=_prompt_text_for_round(round_row),
        evaluation_guidelines=_guidelines_for_round(round_row),
        responses=[
            AnonResponseOut(
                response_id=r.id,
                anonymous_label=r.anonymous_label,
                display_position=r.display_position,
                text=r.text,
                status=r.status,  # type: ignore
                error_message=r.error_message,
            )
            for r in responses
        ],
        all_failed=all_failed,
        message="All models failed for this round. Please retry." if all_failed else None,
    )


@router.get("/rounds", response_model=list[RoundHistoryOut])
def list_rounds(
    db: Session = Depends(get_db),
    current_user: User | None = Depends(_require_user_if_enabled),
):
    stmt = select(Round).options(
        joinedload(Round.prompt),
        joinedload(Round.responses),
        joinedload(Round.votes),
    )
    if current_user is not None:
        stmt = stmt.where(Round.user_id == current_user.id)
    rounds = db.execute(stmt.order_by(Round.created_at.desc()).limit(100)).unique().scalars().all()
    round_ids = [r.id for r in rounds]
    verdicts_by_round: dict[str, JudgeVerdict] = {}
    if round_ids:
        for jv in db.execute(select(JudgeVerdict).where(JudgeVerdict.round_id.in_(round_ids))).scalars().all():
            verdicts_by_round[jv.round_id] = jv
    out = []
    for r in rounds:
        responses = list(r.responses)
        vote = r.votes[0] if r.votes else None
        jv = verdicts_by_round.get(r.id)
        human_choice = vote.choice if vote else None
        judge_choice = jv.choice if (jv and jv.status == "success") else None
        if human_choice and judge_choice and human_choice in ("A", "B", "C", "tie", "none") and judge_choice in ("A", "B", "C", "tie", "none"):
            agreement = "same" if human_choice == judge_choice else "different"
        else:
            agreement = "unavailable"
        out.append(RoundHistoryOut(
            id=r.id,
            category=r.category,  # type: ignore
            prompt_text=_prompt_text_for_round(r),
            status=r.status,
            created_at=r.created_at,
            voted=len(r.votes) > 0,
            response_count=len(responses),
            success_count=sum(1 for x in responses if x.status == "success"),
            human_choice=human_choice,
            judge_choice=judge_choice,
            agreement=agreement,
        ))
    return out


@router.get("/rounds/{round_id}")
def get_round(
    round_id: str,
    evaluator_id: str | None = None,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(_require_user_if_enabled),
):
    round_row = db.execute(
        select(Round).options(joinedload(Round.prompt), joinedload(Round.responses), joinedload(Round.votes)).where(Round.id == round_id)
    ).unique().scalar_one_or_none()
    if not round_row:
        raise HTTPException(status_code=404, detail="Round not found")
    if current_user is not None and round_row.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Round not found")
    responses = sorted(round_row.responses, key=lambda r: r.display_position)
    effective_evaluator_id = current_user.id if current_user is not None else evaluator_id
    my_vote = None
    if effective_evaluator_id:
        my_vote = next((v for v in round_row.votes if v.evaluator_id == effective_evaluator_id), None)
    reveal = my_vote is not None
    base = {
        "round_id": round_row.id,
        "category": round_row.category,
        "prompt_text": _prompt_text_for_round(round_row),
        "evaluation_guidelines": _guidelines_for_round(round_row),
        "created_at": round_row.created_at,
        "voted": len(round_row.votes) > 0,
        "my_vote_recorded": reveal,
    }
    if not reveal:
        base["responses"] = [
            {
                "response_id": r.id,
                "anonymous_label": r.anonymous_label,
                "display_position": r.display_position,
                "text": r.text,
                "status": r.status,
                "error_message": r.error_message,
            }
            for r in responses
        ]
        return base
    # reveal after vote
    verdict = db.execute(select(JudgeVerdict).where(JudgeVerdict.round_id == round_row.id)).scalar_one_or_none()
    base["choice"] = my_vote.choice
    base["is_tie"] = my_vote.choice == "tie"
    base["is_negative"] = my_vote.choice == "none"
    base["your_vote_response_id"] = my_vote.winning_response_id
    base["agreement"] = compute_agreement(my_vote, verdict)
    base["judge_verdict"] = (
        JudgeVerdictOut(
            judge_provider=verdict.judge_provider,
            judge_model_id=verdict.judge_model_id,
            status=verdict.status,
            choice=verdict.choice,  # type: ignore
            winning_response_id=verdict.winning_response_id,
            reasoning=verdict.reasoning,
            error_message=verdict.error_message,
            latency_ms=verdict.latency_ms,
            input_tokens=verdict.input_tokens,
            output_tokens=verdict.output_tokens,
            estimated_cost=verdict.estimated_cost,
        ).model_dump()
        if verdict
        else None
    )
    base["responses"] = [
        {
            "response_id": r.id,
            "anonymous_label": r.anonymous_label,
            "display_position": r.display_position,
            "model_key": r.model_key,
            "provider": r.provider,
            "model_id": r.model_id,
            "text": r.text,
            "status": r.status,
            "error_message": r.error_message,
            "latency_ms": r.latency_ms,
            "input_tokens": r.input_tokens,
            "output_tokens": r.output_tokens,
            "actual_cost": r.actual_cost,
            "estimated_cost": r.estimated_cost,
            "is_winner": (my_vote.winning_response_id == r.id),
        }
        for r in responses
    ]
    return base


@router.post("/rounds/{round_id}/vote", response_model=VoteResultOut)
async def vote_round(
    round_id: str,
    payload: VoteCreate,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(_require_user_if_enabled),
):
    if settings.rate_limit_enabled:
        ip = get_client_ip(request)
        identifier = f"user:{current_user.id}" if current_user else f"ip:{ip}"
        rl = check_vote_rate_limit(identifier, ip)
        apply_rate_limit_headers(response, rl)
    round_row = db.execute(
        select(Round).options(joinedload(Round.prompt), joinedload(Round.responses), joinedload(Round.votes)).where(Round.id == round_id)
    ).unique().scalar_one_or_none()
    if not round_row:
        raise HTTPException(status_code=404, detail="Round not found")
    if current_user is not None and round_row.user_id is not None and round_row.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Round not found")

    effective_evaluator_id = current_user.id if current_user is not None else payload.evaluator_id
    existing = next((v for v in round_row.votes if v.evaluator_id == effective_evaluator_id), None)
    if existing:
        raise HTTPException(status_code=409, detail="You have already voted on this round")

    responses = sorted(round_row.responses, key=lambda r: r.display_position)
    by_id = {r.id: r for r in responses}
    by_label = {r.anonymous_label: r for r in responses}

    if payload.choice is not None:
        resolved_choice = payload.choice
        if resolved_choice in ("tie", "none"):
            resolved_winning_id = None
        else:
            target = by_label.get(resolved_choice)
            if not target:
                raise HTTPException(status_code=400, detail=f"Choice {resolved_choice} does not exist in this round")
            if payload.winning_response_id and payload.winning_response_id != target.id:
                raise HTTPException(status_code=400, detail="winning_response_id does not match choice")
            resolved_winning_id = target.id
    elif payload.is_negative:
        resolved_choice = "none"
        resolved_winning_id = None
    elif payload.is_tie:
        resolved_choice = "tie"
        resolved_winning_id = None
    else:
        if not payload.winning_response_id or payload.winning_response_id not in by_id:
            raise HTTPException(status_code=400, detail="winning_response_id does not belong to this round")
        resolved_winning_id = payload.winning_response_id
        resolved_choice = by_id[resolved_winning_id].anonymous_label  # type: ignore

    # A negative ("none") vote is valid even when no model returned a usable answer.
    success_count = sum(1 for r in responses if r.status == "success")
    if success_count == 0 and resolved_choice != "none":
        raise HTTPException(status_code=400, detail="Cannot vote on a round where all models failed unless you mark it negative")

    vote = Vote(
        round_id=round_row.id,
        user_id=current_user.id if current_user is not None else None,
        evaluator_id=effective_evaluator_id,
        choice=resolved_choice,
        winning_response_id=resolved_winning_id,
    )
    db.add(vote)
    try:
        db.commit()
    except Exception:
        db.rollback()
        # likely unique constraint race
        existing2 = db.execute(select(Vote).where(Vote.round_id == round_id, Vote.evaluator_id == effective_evaluator_id)).scalar_one_or_none()
        if existing2:
            raise HTTPException(status_code=409, detail="You have already voted on this round") from None
        raise
    db.refresh(vote)

    prompt_text = _prompt_text_for_round(round_row)
    verdict = await run_judge_for_round(db, round_row, prompt_text, responses)
    agreement = compute_agreement(vote, verdict)

    return VoteResultOut(
        round_id=round_row.id,
        category=round_row.category,  # type: ignore
        prompt_text=prompt_text,
        choice=vote.choice,  # type: ignore
        your_vote_response_id=vote.winning_response_id,
        is_tie=(vote.choice == "tie"),
        is_negative=(vote.choice == "none"),
        judge_verdict=JudgeVerdictOut(
            judge_provider=verdict.judge_provider,
            judge_model_id=verdict.judge_model_id,
            status=verdict.status,
            choice=verdict.choice,  # type: ignore
            winning_response_id=verdict.winning_response_id,
            reasoning=verdict.reasoning,
            error_message=verdict.error_message,
            latency_ms=verdict.latency_ms,
            input_tokens=verdict.input_tokens,
            output_tokens=verdict.output_tokens,
            estimated_cost=verdict.estimated_cost,
        ),
        agreement=agreement,
        responses=[
            RevealedResponseOut(
                response_id=r.id,
                anonymous_label=r.anonymous_label,
                display_position=r.display_position,
                model_key=r.model_key,
                provider=r.provider,
                model_id=r.model_id,
                text=r.text,
                status=r.status,  # type: ignore
                error_message=r.error_message,
                latency_ms=r.latency_ms,
                input_tokens=r.input_tokens,
                output_tokens=r.output_tokens,
                actual_cost=r.actual_cost,
                estimated_cost=r.estimated_cost,
                is_winner=(vote.winning_response_id == r.id),
            )
            for r in responses
        ],
    )


@router.post("/rounds/{round_id}/responses/{response_id}/retry", response_model=AnonResponseOut)
async def retry_round_response(round_id: str, response_id: str, db: Session = Depends(get_db)):
    round_row = db.execute(
        select(Round).options(joinedload(Round.prompt), joinedload(Round.responses)).where(Round.id == round_id)
    ).unique().scalar_one_or_none()
    if not round_row:
        raise HTTPException(status_code=404, detail="Round not found")

    resp = next((r for r in round_row.responses if r.id == response_id), None)
    if not resp:
        raise HTTPException(status_code=404, detail="Response not found")

    providers = {p.model_key: p for p in get_configured_providers()}
    provider = providers.get(resp.model_key)
    if not provider:
        raise HTTPException(status_code=400, detail=f"Provider {resp.model_key} is not configured")

    prompt_text = _prompt_text_for_round(round_row)
    res = await provider.generate(
        prompt=prompt_text,
        system_prompt=SYSTEM_PROMPT,
        temperature=0.7,
        max_tokens=900,
        timeout_s=getattr(provider, "timeout_seconds", 30.0),
    )
    resp.text = res.text
    resp.status = res.status
    resp.error_message = res.error_message
    resp.latency_ms = res.latency_ms
    resp.input_tokens = res.input_tokens
    resp.output_tokens = res.output_tokens
    resp.actual_cost = res.actual_cost
    resp.estimated_cost = res.estimated_cost
    db.commit()
    db.refresh(resp)

    return AnonResponseOut(
        response_id=resp.id,
        anonymous_label=resp.anonymous_label,
        display_position=resp.display_position,
        text=resp.text,
        status=resp.status,  # type: ignore
        error_message=resp.error_message,
    )
