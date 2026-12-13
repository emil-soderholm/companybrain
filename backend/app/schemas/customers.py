"""Pydantic models for customer API responses."""

from datetime import date, datetime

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


class CustomerAgreementSummary(BaseModel):
    """Support agreement summary attached to a customer record."""

    agreement_id: str
    title: str
    support_plan: str
    valid_from: date
    valid_until: date
    status: str
    pdf_filename: str
    pdf_url: str


class CustomerLaptopSummary(BaseModel):
    """Registered laptop summary attached to a customer record."""

    device_id: str
    manufacturer: str
    model: str
    serial_number: str
    operating_system: str
    site: str
    status: str


class CustomerTicketSummary(BaseModel):
    """Support ticket summary attached to a customer record."""

    ticket_id: str
    device_id: str | None
    opened_at: datetime
    title: str
    description: str
    status: str
    resolution: str | None


class CustomerDetails(CustomerSummary):
    """Full customer record with agreements, registered laptops, and tickets."""

    agreements: list[CustomerAgreementSummary]
    laptops: list[CustomerLaptopSummary]
    tickets: list[CustomerTicketSummary]
