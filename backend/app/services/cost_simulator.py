from __future__ import annotations

import math
import statistics
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Response, Round, Vote

PRICE_AS_OF = "2026-03-01"

# Sensible paid-variant per-million-token fallback prices (input, output) in USD
# used when model config specifies $0 (free-tier) pricing.
_PAID_FALLBACK_PRICES: dict[str, tuple[float, float]] = {
    "openrouter-nemotron-3-ultra": (0.80, 2.40),
    "openrouter-nemotron-nano": (0.20, 0.60),
    "openrouter-liquid-lfm3": (0.10, 0.30),
}
_DEFAULT_PAID_FALLBACK = (0.50, 1.50)


def _percentile(sorted_vals: list[int | float], pct: float) -> float:
    """Compute linear-interpolated percentile (0..100) on a pre-sorted sequence."""
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(sorted_vals[int(k)])
    return float(sorted_vals[f] + (k - f) * (sorted_vals[c] - sorted_vals[f]))


def _resolve_paid_prices(model_cfg: dict) -> tuple[float, float]:
    """Return paid-variant (price_in, price_out) per 1M tokens, never $0."""
    model_key = model_cfg["key"]
    fallback_in, fallback_out = _PAID_FALLBACK_PRICES.get(model_key, _DEFAULT_PAID_FALLBACK)
    raw_in = float(model_cfg.get("price_input_per_mtok") or 0.0)
    raw_out = float(model_cfg.get("price_output_per_mtok") or 0.0)
    price_in = raw_in if raw_in > 0.0 else fallback_in
    price_out = raw_out if raw_out > 0.0 else fallback_out
    return price_in, price_out


def _data_quality_label(sample_size: int) -> str:
    if sample_size == 0:
        return "no_data"
    if sample_size < 5:
        return "low_sample"
    return "ok"


def simulate_costs(
    db: Session,
    *,
    category: str | None = None,
    requests_per_month: int = 5000,
    avg_input_tokens_override: float | None = None,
    retry_rate: float = 0.0,
) -> dict:
    """Aggregate successful response token stats and simulate monthly model costs."""
    clean_category = category.strip() if category and category.strip() else None

    resp_stmt = (
        select(
            Response.model_key,
            Response.input_tokens,
            Response.output_tokens,
        )
        .join(Round, Round.id == Response.round_id)
        .where(Response.status == "success")
        .where(Response.input_tokens.is_not(None))
        .where(Response.output_tokens.is_not(None))
    )
    if clean_category is not None:
        resp_stmt = resp_stmt.where(Round.category == clean_category)

    tokens_by_model: dict[str, tuple[list[int], list[int]]] = defaultdict(lambda: ([], []))
    for model_key, in_tok, out_tok in db.execute(resp_stmt).all():
        ins, outs = tokens_by_model[model_key]
        ins.append(int(in_tok))
        outs.append(int(out_tok))

    # Human win rate per model_key in the selected category.
    vote_stmt = (
        select(Vote.winning_response_id, Round.id)
        .join(Round, Round.id == Vote.round_id)
        .where(Vote.choice.in_(("A", "B", "C")))
        .where(Vote.winning_response_id.is_not(None))
    )
    if clean_category is not None:
        vote_stmt = vote_stmt.where(Round.category == clean_category)

    votes = db.execute(vote_stmt).all()
    win_counts: dict[str, int] = defaultdict(int)
    sample_counts: dict[str, int] = defaultdict(int)

    if votes:
        voted_round_ids = {round_id for _, round_id in votes}
        winning_resp_ids = {resp_id for resp_id, _ in votes if resp_id is not None}

        round_models_stmt = select(Response.round_id, Response.model_key, Response.id).where(
            Response.round_id.in_(voted_round_ids)
        )
        round_to_models: dict[str, set[str]] = defaultdict(set)
        resp_id_to_model: dict[str, str] = {}
        for r_id, m_key, resp_id in db.execute(round_models_stmt).all():
            round_to_models[r_id].add(m_key)
            if resp_id in winning_resp_ids:
                resp_id_to_model[resp_id] = m_key

        for win_resp_id, r_id in votes:
            for m_key in round_to_models.get(r_id, ()):
                sample_counts[m_key] += 1
            winner_key = resp_id_to_model.get(win_resp_id)
            if winner_key:
                win_counts[winner_key] += 1

    effective_requests = requests_per_month * (1.0 + retry_rate / 100.0)
    models_out: list[dict] = []

    for cfg in settings.model_configs():
        model_key = cfg["key"]
        price_in, price_out = _resolve_paid_prices(cfg)
        ins, outs = tokens_by_model.get(model_key, ([], []))
        sample_size = len(outs)

        if sample_size > 0:
            avg_in = sum(ins) / sample_size
            avg_out = sum(outs) / sample_size
            sorted_outs = sorted(outs)
            median_out = float(statistics.median(sorted_outs))
            p90_out = _percentile(sorted_outs, 90.0)
        else:
            avg_in = 0.0
            avg_out = 0.0
            median_out = 0.0
            p90_out = 0.0

        effective_input_tokens = (
            float(avg_input_tokens_override) if avg_input_tokens_override is not None else avg_in
        )
        cost_per_request = (effective_input_tokens * price_in + avg_out * price_out) / 1_000_000.0
        monthly_cost_typical = effective_requests * cost_per_request
        monthly_cost_high = effective_requests * (
            (effective_input_tokens * price_in + p90_out * price_out) / 1_000_000.0
        )

        win_sample_size = sample_counts.get(model_key, 0)
        win_rate = (
            round(win_counts.get(model_key, 0) / win_sample_size, 4) if win_sample_size > 0 else None
        )

        models_out.append(
            {
                "model_key": model_key,
                "display_name": cfg.get("display_name", model_key),
                "provider": cfg.get("provider", ""),
                "price_input_per_mtok": price_in,
                "price_output_per_mtok": price_out,
                "price_as_of": PRICE_AS_OF,
                "sample_size": sample_size,
                "data_quality": _data_quality_label(sample_size),
                "avg_input_tokens": round(avg_in, 2),
                "avg_output_tokens": round(avg_out, 2),
                "median_output_tokens": round(median_out, 2),
                "p90_output_tokens": round(p90_out, 2),
                "effective_input_tokens": round(effective_input_tokens, 2),
                "cost_per_request": round(cost_per_request, 6),
                "monthly_cost_typical": round(monthly_cost_typical, 4),
                "monthly_cost_high": round(monthly_cost_high, 4),
                "win_rate": win_rate,
                "win_sample_size": win_sample_size,
            }
        )

    return {
        "category": clean_category,
        "requests_per_month": requests_per_month,
        "avg_input_tokens_override": avg_input_tokens_override,
        "retry_rate": retry_rate,
        "effective_requests": round(effective_requests, 2),
        "price_as_of": PRICE_AS_OF,
        "models": models_out,
    }
