"""Loan inventory HTTP endpoints."""

import psycopg
from fastapi import APIRouter, HTTPException, status

from app.schemas.loan_inventory import LoanInventoryResponse
from app.services.loan_inventory import SNAPSHOT_WARNING, list_loan_inventory

# Lainakonevaraston HTTP-reititin (/api/loan-inventory).
router = APIRouter(
    prefix="/loan-inventory",
    tags=["loan-inventory"],
)


# Palauttaa viimeisimmän varastotilannekuvan sekä aina mukana kulkevan snapshot_warning-huomautuksen,
# jotta teknikko muistaa varmistaa todellisen saatavuuden päivystäjältä ennen noutolupausta.
@router.get(
    "",
    response_model=LoanInventoryResponse,
    summary="List loan laptop inventory snapshot",
    responses={
        503: {"description": "PostgreSQL is unavailable"},
    },
)
def get_loan_inventory() -> LoanInventoryResponse:
    """Return loaner laptop inventory snapshot and confirmation caveat."""
    try:
        items = list_loan_inventory()
    except psycopg.Error as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Loan inventory data is temporarily unavailable.",
        ) from error

    # Lasketaan tuorein tarkistusleima koko listasta näytettäväksi käyttöliittymän ylätunnisteessa.
    latest_checked_at = max((item["last_checked_at"] for item in items), default=None)
    return LoanInventoryResponse(
        items=items,
        count=len(items),
        last_checked_at=latest_checked_at,
        snapshot_warning=SNAPSHOT_WARNING,
    )
