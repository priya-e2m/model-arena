from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import User
from app.services.app_rate_limit import AuthRequiredError
from app.services.auth import get_optional_user
from app.services.cost_simulator import simulate_costs

router = APIRouter(tags=["insights"])


def _require_insights_access(user: User | None = Depends(get_optional_user)) -> User | None:
    if not settings.cost_simulator_enabled:
        raise HTTPException(status_code=404, detail="Not found")
    if settings.auth_enabled and user is None:
        raise AuthRequiredError()
    return user


@router.get("/insights/cost-simulator")
def get_cost_simulator(
    category: str | None = Query(default=None),
    requests_per_month: int = Query(default=5000, ge=1, le=100_000_000),
    avg_input_tokens: float | None = Query(default=None, gt=0),
    retry_rate: float = Query(default=0.0, ge=0.0, le=100.0),
    db: Session = Depends(get_db),
    _user: User | None = Depends(_require_insights_access),
):
    return simulate_costs(
        db,
        category=category,
        requests_per_month=requests_per_month,
        avg_input_tokens_override=avg_input_tokens,
        retry_rate=retry_rate,
    )
