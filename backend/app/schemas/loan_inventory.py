"""Pydantic models for loan laptop inventory API responses."""

from datetime import datetime

from pydantic import BaseModel


# Yksittäisen lainakoneen tilannekuvamalli (esim. LOAN-301..LOAN-304).
class LoanInventoryItem(BaseModel):
    """Single loaner laptop snapshot record."""

    loan_device_id: str
    model: str
    pickup_site: str
    status: str
    last_checked_at: datetime


# Koko lainavaraston vastaus: snapshot_warning ja last_checked_at varmistavat,
# ettei teknikko lupaa varakoneen noutoa pelkän vanhan tilannekuvan perusteella.
class LoanInventoryResponse(BaseModel):
    """Loaner laptop inventory snapshot with confirmation warning."""

    items: list[LoanInventoryItem]
    count: int
    last_checked_at: datetime | None
    snapshot_warning: str
