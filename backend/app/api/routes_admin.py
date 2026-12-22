from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.models import User
from app.services.app_rate_limit import get_security_events
from app.services.auth import get_current_user

router = APIRouter(prefix="/admin", tags=["admin"])


def _require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return current_user


@router.get("/security-events")
def list_security_events(_admin: User = Depends(_require_admin)):
    return {"events": get_security_events()}
