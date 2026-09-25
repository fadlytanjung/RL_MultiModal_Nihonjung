"""Admin: usage aggregates + quota (doc 15 §2)."""
import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query

from app.core.config import get_settings
from app.core.deps import SessionDep, require_role
from app.schemas.admin import AdminUsageOut
from app.services.admin_service import AdminService

router = APIRouter(tags=["admin"], dependencies=[Depends(require_role("admin"))])


@router.get("/admin/usage", response_model=AdminUsageOut)
async def admin_usage(
    session: SessionDep,
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    user_id: uuid.UUID | None = None,
    q: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> AdminUsageOut:
    """Per-user usage + spend for a date range (defaults: month-to-date, all users)."""
    return await AdminService(session, get_settings()).usage_report(
        from_=from_,
        to=to,
        user_id=user_id,
        q=q,
        limit=limit,
        offset=offset,
    )
