"""Pydantic models for support agreement API responses."""

from datetime import date

from pydantic import BaseModel


class AgreementDetails(BaseModel):
    """Support agreement metadata and PDF link."""

    agreement_id: str
    customer_id: str
    organisation_name: str
    title: str
    support_plan: str
    valid_from: date
    valid_until: date
    status: str
    pdf_filename: str
    pdf_url: str
