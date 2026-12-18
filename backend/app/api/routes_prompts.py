from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Prompt
from app.schemas import PromptOut

router = APIRouter(tags=["prompts"])


@router.get("/prompts", response_model=list[PromptOut])
def list_prompts(category: str | None = Query(default=None), db: Session = Depends(get_db)):
    stmt = select(Prompt).where(Prompt.is_seeded == True)  # noqa: E712
    if category:
        stmt = stmt.where(Prompt.category == category)
    stmt = stmt.order_by(Prompt.category.asc(), Prompt.title.asc())
    rows = db.execute(stmt).scalars().all()
    return [
        PromptOut(
            id=p.id,
            title=p.title,
            category=p.category,  # type: ignore
            prompt_text=p.prompt_text,
            evaluation_guidelines=p.evaluation_guidelines,
            is_seeded=p.is_seeded,
        )
        for p in rows
    ]
