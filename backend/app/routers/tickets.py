"""Support ticket HTTP endpoints."""

import psycopg
from fastapi import APIRouter, HTTPException, status

from app.schemas.tickets import TicketDetails
from app.services.tickets import get_ticket_details

router = APIRouter(
    prefix="/tickets",
    tags=["tickets"],
)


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
