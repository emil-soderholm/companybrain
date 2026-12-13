"""Pydantic models for support agreement API responses."""

from datetime import date

from pydantic import BaseModel


# Tukisopimuksen metatietomalli: raskas PDF-binääri (pdf_bytes) jätetään tietoisesti pois
# tästä JSON-mallista ja tarjotaan erillisestä pdf_url-polusta (/api/agreements/{id}/pdf).
class AgreementDetails(BaseModel):
    """Support agreement metadata and PDF link."""

    agreement_id: str
    customer_id: str
    organisation_name: str
    title: str
    support_plan: str
    valid_from: date
    valid_until: date
    # Laskettu voimassaolotila ("Current", "Expired" tai "Upcoming") annetun päivän perusteella.
    status: str
    pdf_filename: str
    pdf_url: str
