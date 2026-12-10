"""Pydantic models for customer API responses."""

from pydantic import BaseModel


class CustomerSummary(BaseModel):
    """Customer fields returned by the search endpoint."""

    customer_id: str
    organisation_name: str
    support_email: str
    site: str


class CustomerSearchResponse(BaseModel):
    """Response containing matching customers and their count."""

    items: list[CustomerSummary]
    count: int