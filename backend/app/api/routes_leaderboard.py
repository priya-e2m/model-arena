from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.db import get_db
from app.models import JudgeVerdict, Response, Round, User, Vote
from app.providers.registry import get_provider_catalog
from app.schemas import (
    CategoryAgreementOut,
    ComparisonModelRowOut,
    ComparisonRoundOut,
    LeaderboardComparisonOut,
    LeaderboardOut,
    LeaderboardRowOut,
    RevealedResponseOut,
)
from app.services.app_rate_limit import AuthRequiredError
from app.services.auth import get_optional_user
from app.services.judge import compute_agreement

router = APIRouter(tags=["leaderboard"])


def _require_leaderboard_access(user: User | None = Depends(get_optional_user)) -> User | None:
    if settings.auth_enabled and not settings.public_leaderboard and user is None:
        raise AuthRequiredError()
    return user


@router.get("/leaderboard", response_model=LeaderboardOut)
def get_leaderboard(
    category: str | None = Query(default=None),
    include_demo: bool = Query(default=settings.include_demo_data),
    db: Session = Depends(get_db),
    _user: User | None = Depends(_require_leaderboard_access),
):
    # Main quality metrics: only complete 3-model voted rounds.
    vote_counts = (
        select(Vote.round_id.label("round_id"), func.count(Vote.id).label("vote_count"))
        .group_by(Vote.round_id)
        .subquery()
    )
    resp_counts = (
        select(Response.round_id.label("round_id"), func.count(Response.id).label("resp_count"))
        .group_by(Response.round_id)
        .subquery()
    )
    eligible_rounds_stmt = (
        select(Round.id)
        .join(vote_counts, vote_counts.c.round_id == Round.id)
        .join(resp_counts, resp_counts.c.round_id == Round.id)
        .where(Round.status == "completed")
        .where(vote_counts.c.vote_count > 0)
        .where(resp_counts.c.resp_count == 3)
    )
    if category:
        eligible_rounds_stmt = eligible_rounds_stmt.where(Round.category == category)
    eligible_round_ids = {r for (r,) in db.execute(eligible_rounds_stmt).all()}

    # Canonical vote per round (latest) to keep win rate well-defined even if multiple evaluators voted.
    canonical_vote_by_round: dict[str, Vote] = {}
    if eligible_round_ids:
        vote_rows = db.execute(
            select(Vote).where(Vote.round_id.in_(eligible_round_ids)).order_by(Vote.round_id.asc(), Vote.created_at.desc())
        ).scalars().all()
        for v in vote_rows:
            if v.round_id not in canonical_vote_by_round:
                canonical_vote_by_round[v.round_id] = v

    resp_stmt = select(Response).join(Round, Round.id == Response.round_id)
    if category:
        resp_stmt = resp_stmt.where(Round.category == category)
    if not include_demo:
        resp_stmt = resp_stmt.where(Round.is_demo.is_(False))
    responses = db.execute(resp_stmt).scalars().all()

    catalog = {m["key"]: m for m in get_provider_catalog()}
    stats: dict[str, dict] = {}
    for key, meta in catalog.items():
        stats[key] = {
            "model_key": key,
            "provider": meta["provider"],
            "model_id": meta["model_id"],
            "display_name": meta.get("display_name", key),
            "evaluated_rounds": 0,
            "wins": 0,
            "latency_sum": 0.0,
            "latency_n": 0,
            "est_cost_sum": 0.0,
            "est_cost_n": 0,
            "actual_cost_sum": 0.0,
            "actual_cost_n": 0,
            "success_count": 0,
            "failure_count": 0,
            "timeout_count": 0,
            "total_responses": 0,
        }

    verdict_by_round: dict[str, JudgeVerdict] = {}
    if eligible_round_ids:
        verdicts = db.execute(
            select(JudgeVerdict).where(JudgeVerdict.round_id.in_(list(eligible_round_ids)))
        ).scalars().all()
        verdict_by_round = {vd.round_id: vd for vd in verdicts}

    counted_round_model: set[tuple[str, str]] = set()
    counted_judge_round_model: set[tuple[str, str]] = set()
    for r in responses:
        s = stats.setdefault(r.model_key, {
            "model_key": r.model_key,
            "provider": r.provider,
            "model_id": r.model_id,
            "display_name": catalog.get(r.model_key, {}).get("display_name", r.model_key),
            "evaluated_rounds": 0,
            "wins": 0,
            "latency_sum": 0.0, "latency_n": 0,
            "est_cost_sum": 0.0, "est_cost_n": 0,
            "actual_cost_sum": 0.0, "actual_cost_n": 0,
            "success_count": 0, "failure_count": 0, "timeout_count": 0, "total_responses": 0,
        })
        s["total_responses"] += 1
        if r.status == "success":
            s["success_count"] += 1
            if r.latency_ms is not None:
                s["latency_sum"] += float(r.latency_ms)
                s["latency_n"] += 1
            if r.estimated_cost is not None:
                s["est_cost_sum"] += float(r.estimated_cost)
                s["est_cost_n"] += 1
            if r.actual_cost is not None:
                s["actual_cost_sum"] += float(r.actual_cost)
                s["actual_cost_n"] += 1
        else:
            s["failure_count"] += 1
            if r.status == "timeout":
                s["timeout_count"] += 1

        if r.round_id in eligible_round_ids:
            key = (r.round_id, r.model_key)
            if key not in counted_round_model:
                s["evaluated_rounds"] += 1
                counted_round_model.add(key)
            v = canonical_vote_by_round.get(r.round_id)
            if v and v.choice in ("A", "B", "C") and v.winning_response_id == r.id:
                # count once per round (canonical vote)
                s["wins"] += 1
            vd = verdict_by_round.get(r.round_id)
            if vd and vd.status == "success":
                if key not in counted_judge_round_model:
                    s["judge_evaluated_rounds"] = s.get("judge_evaluated_rounds", 0) + 1
                    counted_judge_round_model.add(key)
                if vd.winning_response_id == r.id:
                    s["judge_wins"] = s.get("judge_wins", 0) + 1

    rows: list[LeaderboardRowOut] = []
    for s in stats.values():
        evaluated = s["evaluated_rounds"]
        win_rate = (s["wins"] / evaluated) if evaluated > 0 else 0.0
        j_eval = s.get("judge_evaluated_rounds", 0)
        j_wins = s.get("judge_wins", 0)
        j_win_rate = (j_wins / j_eval) if j_eval > 0 else 0.0
        total = s["total_responses"]
        rows.append(LeaderboardRowOut(
            model_key=s["model_key"],
            provider=s["provider"],
            model_id=s["model_id"],
            display_name=s["display_name"],
            evaluated_rounds=evaluated,
            wins=s["wins"],
            win_rate=round(win_rate, 4),
            judge_evaluated_rounds=j_eval,
            judge_wins=j_wins,
            judge_win_rate=round(j_win_rate, 4),
            avg_latency_ms=round(s["latency_sum"] / s["latency_n"], 2) if s["latency_n"] else None,
            avg_estimated_cost=round(s["est_cost_sum"] / s["est_cost_n"], 8) if s["est_cost_n"] else None,
            avg_actual_cost=round(s["actual_cost_sum"] / s["actual_cost_n"], 8) if s["actual_cost_n"] else None,
            success_rate=round((s["success_count"] / total), 4) if total else 0.0,
            failure_count=s["failure_count"],
            timeout_count=s["timeout_count"],
            success_count=s["success_count"],
            total_responses=total,
        ))

    rows.sort(key=lambda r: (r.win_rate, r.evaluated_rounds, -(r.avg_latency_ms or 10**9)), reverse=True)
    tie_rounds = sum(1 for v in canonical_vote_by_round.values() if v.choice == "tie")
    negative_rounds = sum(1 for v in canonical_vote_by_round.values() if v.choice == "none")
    return LeaderboardOut(
        category=category,  # type: ignore[arg-type]
        rows=rows,
        tie_rounds=tie_rounds,
        negative_rounds=negative_rounds,
    )


@router.get("/leaderboard/comparison", response_model=LeaderboardComparisonOut)
def get_leaderboard_comparison(
    category: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _user: User | None = Depends(_require_leaderboard_access),
):
    stmt = select(Round).options(joinedload(Round.prompt), joinedload(Round.responses), joinedload(Round.votes))
    if category:
        stmt = stmt.where(Round.category == category)
    rounds = db.execute(stmt).unique().scalars().all()

    voted_rounds = [r for r in rounds if len(r.responses) == 3 and len(r.votes) > 0]
    round_ids = [r.id for r in voted_rounds]
    verdict_by_round: dict[str, JudgeVerdict] = {}
    if round_ids:
        verdicts = db.execute(select(JudgeVerdict).where(JudgeVerdict.round_id.in_(round_ids))).scalars().all()
        verdict_by_round = {vd.round_id: vd for vd in verdicts}

    catalog = get_provider_catalog()
    model_stats: dict[str, dict] = {
        m["key"]: {
            "display_name": m["display_name"],
            "human_eval": 0,
            "human_wins": 0,
            "judge_eval": 0,
            "judge_wins": 0,
        }
        for m in catalog
    }

    cat_counts: dict[str, dict[str, int]] = {}
    comparison_rounds: list[ComparisonRoundOut] = []
    overall_comparable = 0
    overall_agreements = 0

    for r in sorted(voted_rounds, key=lambda x: x.created_at, reverse=True):
        human_vote = sorted(r.votes, key=lambda v: v.created_at)[0]
        vd = verdict_by_round.get(r.id)
        agreement = compute_agreement(human_vote, vd)
        resp_by_id = {resp.id: resp for resp in r.responses}

        for resp in r.responses:
            ms = model_stats.setdefault(
                resp.model_key,
                {"display_name": resp.model_key, "human_eval": 0, "human_wins": 0, "judge_eval": 0, "judge_wins": 0},
            )
            ms["human_eval"] += 1
            if human_vote.winning_response_id == resp.id:
                ms["human_wins"] += 1
            if vd and vd.status == "success":
                ms["judge_eval"] += 1
                if vd.winning_response_id == resp.id:
                    ms["judge_wins"] += 1

        if agreement != "unavailable":
            overall_comparable += 1
            cc = cat_counts.setdefault(r.category, {"comparable": 0, "agreements": 0})
            cc["comparable"] += 1
            if agreement == "same":
                overall_agreements += 1
                cc["agreements"] += 1

        prompt_text = r.prompt.prompt_text if r.prompt else (r.custom_prompt_text or "")
        human_model_key = resp_by_id[human_vote.winning_response_id].model_key if human_vote.winning_response_id in resp_by_id else None
        judge_model_key = (
            resp_by_id[vd.winning_response_id].model_key
            if vd and vd.winning_response_id and vd.winning_response_id in resp_by_id
            else None
        )

        comparison_rounds.append(
            ComparisonRoundOut(
                round_id=r.id,
                category=r.category,  # type: ignore[arg-type]
                prompt_text=prompt_text,
                created_at=r.created_at,
                human_pick=human_vote.choice,  # type: ignore[arg-type]
                human_model_key=human_model_key,
                judge_pick=vd.choice if (vd and vd.status == "success") else None,  # type: ignore[arg-type]
                judge_model_key=judge_model_key,
                judge_model_id=vd.judge_model_id if vd else None,
                judge_reasoning=vd.reasoning if (vd and vd.status == "success") else (vd.error_message if vd else None),
                agreement=agreement,
                responses=[
                    RevealedResponseOut(
                        response_id=resp.id,
                        anonymous_label=resp.anonymous_label,
                        display_position=resp.display_position,
                        model_key=resp.model_key,
                        provider=resp.provider,
                        vendor=resp.vendor,
                        model_id=resp.model_id,
                        text=resp.text,
                        status=resp.status,  # type: ignore[arg-type]
                        error_message=resp.error_message,
                        latency_ms=resp.latency_ms,
                        input_tokens=resp.input_tokens,
                        output_tokens=resp.output_tokens,
                        actual_cost=resp.actual_cost,
                        estimated_cost=resp.estimated_cost,
                        is_winner=(human_vote.winning_response_id == resp.id),
                    )
                    for resp in sorted(r.responses, key=lambda x: x.display_position)
                ],
            )
        )

    per_category = [
        CategoryAgreementOut(
            category=cat,  # type: ignore[arg-type]
            comparable_rounds=vals["comparable"],
            agreements=vals["agreements"],
            agreement_rate=round(vals["agreements"] / vals["comparable"], 4) if vals["comparable"] else 0.0,
        )
        for cat, vals in sorted(cat_counts.items())
    ]

    model_rows = [
        ComparisonModelRowOut(
            model_key=k,
            display_name=v["display_name"],
            human_evaluated_rounds=v["human_eval"],
            human_wins=v["human_wins"],
            human_win_rate=round(v["human_wins"] / v["human_eval"], 4) if v["human_eval"] else 0.0,
            judge_evaluated_rounds=v["judge_eval"],
            judge_wins=v["judge_wins"],
            judge_win_rate=round(v["judge_wins"] / v["judge_eval"], 4) if v["judge_eval"] else 0.0,
        )
        for k, v in model_stats.items()
    ]

    return LeaderboardComparisonOut(
        category=category,  # type: ignore[arg-type]
        overall_comparable_rounds=overall_comparable,
        overall_agreements=overall_agreements,
        overall_agreement_rate=round(overall_agreements / overall_comparable, 4) if overall_comparable else 0.0,
        per_category_agreement=per_category,
        models=model_rows,
        rounds=comparison_rounds,
    )
