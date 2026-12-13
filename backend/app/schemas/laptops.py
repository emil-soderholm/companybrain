"""Pydantic models for laptop API responses."""

from datetime import datetime
from pydantic import BaseModel


# Pydantic-mallit määrittävät laiterekisterin JSON-rajapinnan ja generoivat automaattisesti
# OpenAPI-kuvauksen frontend-kehitystä (client/src/api/types.ts) varten.
class LaptopSummary(BaseModel):
    """Laptop fields returned by the search endpoint."""

    device_id: str
    customer_id: str
    # Omistavan organisaation nimi liitetään jo hakuvaiheessa, jotta teknikko näkee heti
    # kenelle laite kuuluu ilman erillistä asiakaskutsua (vaatimus 1.1).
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
    # Avoinna tai työn alla olevilla tiketeillä ei vielä ole ratkaisutekstiä (None -> null).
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
    # Laitteen kortille kootaan suoraan kaikki siihen linkitetyt tukipyynnöt aikajärjestyksessä.
    tickets: list[LinkedTicketSummary]