from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.models import Round, Vote
from app.schemas import (
    AnonResponseOut,
    RevealedResponseOut,
    RoundCreate,
    RoundCreatedOut,
    RoundHistoryOut,
    VoteCreate,
    VoteResultOut,
)
from app.services.arena_runner import run_round

router = APIRouter(tags=["rounds"])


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
async def create_round(payload: RoundCreate, db: Session = Depends(get_db)):
    try:
        round_row = await run_round(
            db,
            category=payload.category,
            prompt_id=payload.prompt_id,
            custom_prompt_text=payload.custom_prompt_text,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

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
def list_rounds(db: Session = Depends(get_db)):
    rounds = db.execute(
        select(Round).options(joinedload(Round.prompt), joinedload(Round.responses), joinedload(Round.votes)).order_by(Round.created_at.desc()).limit(100)
    ).unique().scalars().all()
    out = []
    for r in rounds:
        responses = list(r.responses)
        out.append(RoundHistoryOut(
            id=r.id,
            category=r.category,  # type: ignore
            prompt_text=_prompt_text_for_round(r),
            status=r.status,
            created_at=r.created_at,
            voted=len(r.votes) > 0,
            response_count=len(responses),
            success_count=sum(1 for x in responses if x.status == "success"),
        ))
    return out


@router.get("/rounds/{round_id}")
def get_round(round_id: str, evaluator_id: str | None = None, db: Session = Depends(get_db)):
    round_row = db.execute(
        select(Round).options(joinedload(Round.prompt), joinedload(Round.responses), joinedload(Round.votes)).where(Round.id == round_id)
    ).unique().scalar_one_or_none()
    if not round_row:
        raise HTTPException(status_code=404, detail="Round not found")
    responses = sorted(round_row.responses, key=lambda r: r.display_position)
    my_vote = None
    if evaluator_id:
        my_vote = next((v for v in round_row.votes if v.evaluator_id == evaluator_id), None)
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
    base["is_tie"] = my_vote.is_tie
    base["your_vote_response_id"] = my_vote.winning_response_id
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
def vote_round(round_id: str, payload: VoteCreate, db: Session = Depends(get_db)):
    round_row = db.execute(
        select(Round).options(joinedload(Round.prompt), joinedload(Round.responses), joinedload(Round.votes)).where(Round.id == round_id)
    ).unique().scalar_one_or_none()
    if not round_row:
        raise HTTPException(status_code=404, detail="Round not found")

    existing = next((v for v in round_row.votes if v.evaluator_id == payload.evaluator_id), None)
    if existing:
        raise HTTPException(status_code=409, detail="You have already voted on this round")

    responses = sorted(round_row.responses, key=lambda r: r.display_position)
    response_ids = {r.id for r in responses}
    if payload.winning_response_id and payload.winning_response_id not in response_ids:
        raise HTTPException(status_code=400, detail="winning_response_id does not belong to this round")
    if not payload.is_tie and not payload.winning_response_id:
        raise HTTPException(status_code=400, detail="winning_response_id is required unless is_tie is true")

    # Prevent voting on all-failed rounds (no successful answer to compare) unless tie? better reject.
    success_count = sum(1 for r in responses if r.status == "success")
    if success_count == 0:
        raise HTTPException(status_code=400, detail="Cannot vote on a round where all models failed")

    vote = Vote(
        round_id=round_row.id,
        evaluator_id=payload.evaluator_id,
        winning_response_id=payload.winning_response_id,
        is_tie=payload.is_tie,
    )
    db.add(vote)
    try:
        db.commit()
    except Exception:
        db.rollback()
        # likely unique constraint race
        existing2 = db.execute(select(Vote).where(Vote.round_id == round_id, Vote.evaluator_id == payload.evaluator_id)).scalar_one_or_none()
        if existing2:
            raise HTTPException(status_code=409, detail="You have already voted on this round") from None
        raise
    db.refresh(vote)

    return VoteResultOut(
        round_id=round_row.id,
        category=round_row.category,  # type: ignore
        prompt_text=_prompt_text_for_round(round_row),
        your_vote_response_id=vote.winning_response_id,
        is_tie=vote.is_tie,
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
