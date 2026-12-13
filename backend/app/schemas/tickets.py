"""Pydantic models for support ticket API responses."""

from datetime import datetime

from pydantic import BaseModel


# Vuoronvaihtomuistion malli: liitetään tikettiin jotta seuraava vuoro (esim. perjantai-illan
# päivystäjä HD-230:ssa) näkee kirjatut huomiot suoraan tikettinäkymässä.
class ShiftHandoverSummary(BaseModel):
    """Shift handover note linked to a support ticket."""

    source_filename: str
    recorded_at: datetime
    note_text: str


# Tiketin täydellinen vastausmalli: device_id, device_model ja device_status ovat tarkoituksella
# valinnaisia (str | None), koska tili- ja MFA-tiketeillä (kuten HD-210) ei ole laitetta.
# Samoin keskeneräisellä tiketillä resolution on None.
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
