"""Pydantic models for loan laptop inventory API responses."""

from datetime import datetime

from pydantic import BaseModel


class LoanInventoryItem(BaseModel):
    """Single loaner laptop snapshot record."""

    loan_device_id: str
    model: str
    pickup_site: str
    status: str
    last_checked_at: datetime


class LoanInventoryResponse(BaseModel):
    """Loaner laptop inventory snapshot with confirmation warning."""

    items: list[LoanInventoryItem]
    count: int
    last_checked_at: datetime | None
    snapshot_warning: str
