"""Pydantic models for support ticket API responses."""

from datetime import datetime

from pydantic import BaseModel


class ShiftHandoverSummary(BaseModel):
    """Shift handover note linked to a support ticket."""

    source_filename: str
    recorded_at: datetime
    note_text: str


class TicketDetails(BaseModel):
    """Detailed support ticket with customer, optional laptop, and handover notes."""

    ticket_id: str
    customer_id: str
    organisation_name: str
    device_id: str | None
    device_model: str | None
    device_status: str | None
    opened_at: datetime
    title: str
    description: str
    status: str
    resolution: str | None
    handovers: list[ShiftHandoverSummary]
