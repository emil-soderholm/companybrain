"""Pydantic models for laptop API responses."""

from datetime import datetime
from pydantic import BaseModel


class LaptopSummary(BaseModel):
    """Laptop fields returned by the search endpoint."""

    device_id: str
    customer_id: str
    organisation_name: str
    manufacturer: str
    model: str
    serial_number: str
    operating_system: str
    site: str
    status: str


class LaptopSearchResponse(BaseModel):
    """Response containing matching laptops and their count."""

    items: list[LaptopSummary]
    count: int

class LinkedTicketSummary(BaseModel):
    """Support ticket linked to a laptop."""

    ticket_id: str
    opened_at: datetime
    title: str
    status: str
    resolution: str | None


class LaptopDetails(BaseModel):
    """Detailed laptop record with customer and ticket information."""

    device_id: str
    customer_id: str
    organisation_name: str
    manufacturer: str
    model: str
    serial_number: str
    operating_system: str
    site: str
    status: str
    tickets: list[LinkedTicketSummary]