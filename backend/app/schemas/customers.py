"""Asiakas-API:n vastausmallit.

Pydantic määrittää frontendille palautettavat tiedot
ja varmistaa niiden oikeat tietotyypit.
"""

from datetime import date, datetime

from pydantic import BaseModel


# Yhteinen Pydantic-sopimus pitää backendin JSON-rakenteen, OpenAPI-dokumentaation (/api/docs)
# ja frontendin TypeScript-tyypit (client/src/api/types.ts) tiukasti synkronissa.
class CustomerSummary(BaseModel):
    """Asiakashaun perustiedot."""

    customer_id: str
    organisation_name: str
    support_email: str
    site: str


class CustomerSearchResponse(BaseModel):
    """Hakutulokset ja niiden lukumäärä."""

    # Yhtenäinen rakenne helpottaa hakutulosten käsittelyä frontendissä.
    items: list[CustomerSummary]
    count: int


class CustomerAgreementSummary(BaseModel):
    """Asiakkaan tukisopimuksen metatiedot."""

    agreement_id: str
    title: str
    support_plan: str
    valid_from: date
    valid_until: date
    status: str

    # PDF palautetaan erillisestä endpointista.
    # Näin asiakastietojen JSON-vastaus pysyy kevyenä.
    pdf_filename: str
    pdf_url: str


class CustomerLaptopSummary(BaseModel):
    """Asiakkaalle rekisteröidyn kannettavan tiedot."""

    device_id: str
    manufacturer: str
    model: str
    serial_number: str
    operating_system: str
    site: str
    status: str


class CustomerTicketSummary(BaseModel):
    """Asiakkaan tukitiketin tiedot."""

    ticket_id: str

    # Kaikki tukipyynnöt eivät liity tiettyyn laitteeseen.
    device_id: str | None

    opened_at: datetime
    title: str
    description: str
    status: str

    # Keskeneräisellä tiketillä ei välttämättä ole ratkaisua.
    resolution: str | None


class CustomerDetails(CustomerSummary):
    """Asiakkaan perustiedot ja siihen liittyvät tietueet."""

    # Peritään perustiedot CustomerSummary-luokasta,
    # jotta samoja kenttiä ei tarvitse määritellä uudelleen.
    agreements: list[CustomerAgreementSummary]
    laptops: list[CustomerLaptopSummary]
    tickets: list[CustomerTicketSummary]