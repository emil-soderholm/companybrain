"""Customer HTTP endpoints."""

import psycopg
from fastapi import APIRouter, HTTPException, Query, status

from datetime import date

from app.schemas.customers import CustomerDetails, CustomerSearchResponse
from app.services.customers import get_customer_details, search_customers


router = APIRouter(
    prefix="/customers",
    tags=["customers"],
)


@router.get(
    "",
    response_model=CustomerSearchResponse,
    summary="Search customers",
    responses={
        503: {
            "description": "PostgreSQL is unavailable",
        },
    },
)
def get_customers(
    q: str = Query(
        min_length=1,
        max_length=100,
        description="Customer ID or organisation name",
        examples=["CUST-002"],
    ),
) -> CustomerSearchResponse:
    """Search customers by ID or organisation name."""
    normalized_query = q.strip()

    if not normalized_query:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Search query must not be empty.",
        )

    try:
        customers = search_customers(normalized_query)
    except psycopg.Error as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Customer data is temporarily unavailable.",
        ) from error

    return CustomerSearchResponse(
        items=customers,
        count=len(customers),
    )

@router.get(
    "/{customer_id}",
    response_model=CustomerDetails,
    summary="Get customer details",
    responses={
        404: {"description": "Customer not found"},
        503: {"description": "PostgreSQL is unavailable"},
    },
)
def get_customer(
    customer_id: str,
    as_of: date | None = None,
) -> CustomerDetails:
    """Palauttaa asiakkaan perustiedot, laitteet, sopimukset ja tiketit."""

    try:
        customer = get_customer_details(customer_id, as_of)

    except psycopg.Error as error:
        # Tietokantavirhe palautetaan turvallisesti paljastamatta
        # yhteystietoja tai muita sisäisiä virhetietoja.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Customer data is temporarily unavailable.",
        ) from error

    if customer is None:
        # Tuntemattomasta asiakastunnisteesta palautetaan HTTP 404.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer not found.",
        )

    # Pydantic varmistaa, että palautetut tiedot vastaavat
    # frontendille määriteltyä CustomerDetails-rakennetta.
    return CustomerDetails.model_validate(customer)