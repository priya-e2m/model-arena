from __future__ import annotations

from collections import Counter, defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.models import JudgeVerdict, Round, User
from app.services.auth import get_current_user
from app.services.judge import compute_agreement

router = APIRouter(prefix="/me", tags=["me"])


def _prompt_text(r: Round) -> str:
    if r.prompt:
        return r.prompt.prompt_text
    return r.custom_prompt_text or ""


@router.get("/rounds")
def get_my_rounds(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rounds = (
        db.execute(
            select(Round)
            .options(joinedload(Round.prompt), joinedload(Round.responses), joinedload(Round.votes))
            .where(Round.user_id == current_user.id)
            .order_by(Round.created_at.desc())
            .limit(100)
        )
        .unique()
        .scalars()
        .all()
    )
    round_ids = [r.id for r in rounds]
    verdicts_by_round: dict[str, JudgeVerdict] = {}
    if round_ids:
        verdicts = db.execute(select(JudgeVerdict).where(JudgeVerdict.round_id.in_(round_ids))).scalars().all()
        verdicts_by_round = {v.round_id: v for v in verdicts}

    out = []
    for r in rounds:
        my_vote = next((v for v in r.votes if v.user_id == current_user.id or v.evaluator_id == current_user.id), None)
        verdict = verdicts_by_round.get(r.id)
        agreement = compute_agreement(my_vote, verdict) if my_vote else None
        winning_model = None
        if my_vote and my_vote.winning_response_id:
            resp = next((x for x in r.responses if x.id == my_vote.winning_response_id), None)
            if resp:
                winning_model = resp.model_key
        out.append(
            {
                "round_id": r.id,
                "category": r.category,
                "prompt_text": _prompt_text(r),
                "status": r.status,
                "created_at": r.created_at,
                "my_choice": my_vote.choice if my_vote else None,
                "my_winning_model": winning_model,
                "judge_choice": verdict.choice if verdict and verdict.status == "success" else None,
                "agreement": agreement,
            }
        )
    return out


@router.get("/stats")
def get_my_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rounds = (
        db.execute(
            select(Round)
            .options(joinedload(Round.responses), joinedload(Round.votes))
            .where(Round.user_id == current_user.id)
        )
        .unique()
        .scalars()
        .all()
    )
    round_ids = [r.id for r in rounds]
    verdicts_by_round: dict[str, JudgeVerdict] = {}
    if round_ids:
        verdicts = db.execute(select(JudgeVerdict).where(JudgeVerdict.round_id.in_(round_ids))).scalars().all()
        verdicts_by_round = {v.round_id: v for v in verdicts}

    votes_cast = 0
    tie_count = 0
    none_count = 0
    model_wins_by_cat: dict[str, Counter[str]] = defaultdict(Counter)
    agreement_scores: list[float] = []

    for r in rounds:
        my_vote = next((v for v in r.votes if v.user_id == current_user.id or v.evaluator_id == current_user.id), None)
        if not my_vote:
            continue
        votes_cast += 1
        if my_vote.choice == "tie":
            tie_count += 1
        elif my_vote.choice == "none":
            none_count += 1
        elif my_vote.winning_response_id:
            resp = next((x for x in r.responses if x.id == my_vote.winning_response_id), None)
            if resp:
                model_wins_by_cat[r.category][resp.model_key] += 1

        verdict = verdicts_by_round.get(r.id)
        agr = compute_agreement(my_vote, verdict)
        if agr == "same":
            agreement_scores.append(1.0)
        elif agr == "different":
            agreement_scores.append(0.0)

    preferred_model_per_category = {
        cat: counts.most_common(1)[0][0] for cat, counts in model_wins_by_cat.items() if counts
    }
    avg_agreement = (
        round(sum(agreement_scores) / len(agreement_scores), 4) if agreement_scores else None
    )

    return {
        "rounds_played": len(rounds),
        "votes_cast": votes_cast,
        "tie_count": tie_count,
        "none_count": none_count,
        "preferred_model_per_category": preferred_model_per_category,
        "average_judge_agreement": avg_agreement,
    }
