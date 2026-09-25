"""Admin dashboard DTOs (usage / quota — doc 15 §2)."""
import uuid
from datetime import date

from pydantic import BaseModel, Field


class UsageRowOut(BaseModel):
    user_id: uuid.UUID
    display_name: str | None = None
    email: str
    audio_seconds: int
    tokens_in: int
    tokens_out: int
    est_cost_usd: float


class UsageTotalsOut(BaseModel):
    audio_seconds: int
    tokens_in: int
    tokens_out: int
    est_cost_usd: float


class AdminUsageOut(BaseModel):
    ceiling_usd: float
    from_date: date = Field(serialization_alias="from")
    to_date: date = Field(serialization_alias="to")
    items: list[UsageRowOut]
    total: int
    totals: UsageTotalsOut

    model_config = {"populate_by_name": True}
