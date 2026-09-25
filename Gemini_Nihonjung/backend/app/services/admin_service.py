"""Admin orchestration: usage aggregates, quota patches (doc 15 §2)."""
from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.repositories.usage_repo import UsageRepo
from app.schemas.admin import AdminUsageOut, UsageRowOut, UsageTotalsOut


class AdminService:
    def __init__(self, session: AsyncSession, settings: Settings):
        self.s = session
        self.settings = settings
        self.usage = UsageRepo(session)

    async def usage_report(
        self,
        *,
        from_: date | None,
        to: date | None,
        user_id: uuid.UUID | None,
        q: str | None,
        limit: int,
        offset: int,
    ) -> AdminUsageOut:
        today = date.today()
        start = from_ or today.replace(day=1)
        end = to or today
        if start > end:
            raise AppError("invalid_request", 422, "`from` must be on or before `to`")

        items, total, totals = await self.usage.admin_usage_page(
            start=start,
            end=end,
            user_id=user_id,
            q=q,
            limit=limit,
            offset=offset,
        )
        return AdminUsageOut(
            ceiling_usd=self.settings.monthly_cost_ceiling_usd,
            from_date=start,
            to_date=end,
            items=[UsageRowOut(**row) for row in items],
            total=total,
            totals=UsageTotalsOut(**totals),
        )
