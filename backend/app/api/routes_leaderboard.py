from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Response, Round, Vote
from app.providers.registry import get_provider_catalog
from app.schemas import LeaderboardOut, LeaderboardRowOut

router = APIRouter(tags=["leaderboard"])


@router.get("/leaderboard", response_model=LeaderboardOut)
def get_leaderboard(category: str | None = Query(default=None), db: Session = Depends(get_db)):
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

    counted_round_model: set[tuple[str, str]] = set()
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
            if v and (not v.is_tie) and v.winning_response_id == r.id:
                # count once per round (canonical vote)
                s["wins"] += 1

    rows: list[LeaderboardRowOut] = []
    for s in stats.values():
        evaluated = s["evaluated_rounds"]
        win_rate = (s["wins"] / evaluated) if evaluated > 0 else 0.0
        total = s["total_responses"]
        rows.append(LeaderboardRowOut(
            model_key=s["model_key"],
            provider=s["provider"],
            model_id=s["model_id"],
            display_name=s["display_name"],
            evaluated_rounds=evaluated,
            wins=s["wins"],
            win_rate=round(win_rate, 4),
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
    return LeaderboardOut(category=category, rows=rows)  # type: ignore[arg-type]
