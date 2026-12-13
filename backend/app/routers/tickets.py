"""Support ticket HTTP endpoints."""

import psycopg
from fastapi import APIRouter, HTTPException, status

from app.schemas.tickets import TicketDetails
from app.services.tickets import get_ticket_details

# Tukitikettien HTTP-reititin polussa /api/tickets.
router = APIRouter(
    prefix="/tickets",
    tags=["tickets"],
)


# Palauttaa yksittäisen tiketin tiedot myös silloin, kun device_id on null (esim. MFA- ja tilitiketit
# kuten HD-210), sekä mahdolliset vuoronvaihtomuistiot (esim. HD-230 perjantai-illan tapaus).
@router.get(
    "/{ticket_id}",
    response_model=TicketDetails,
    summary="Get support ticket details",
    responses={
        404: {"description": "Ticket was not found"},
        503: {"description": "PostgreSQL is unavailable"},
    },
)
def get_ticket(ticket_id: str) -> TicketDetails:
    """Return a support ticket (with optional device) and linked shift handovers."""
    try:
        ticket = get_ticket_details(ticket_id)
    except psycopg.Error as error:
        # Piilotetaan sisäiset tietokantavirheet loppukäyttäjältä ja palautetaan 503.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Ticket data is temporarily unavailable.",
        ) from error

    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        )

    return TicketDetails.model_validate(ticket)
