"""Pydantic models for laptop API responses."""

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