"""Asiakastietojen HTTP-rajapinnat."""

from datetime import date

import psycopg
from fastapi import APIRouter, HTTPException, Query, status

from app.schemas.customers import CustomerDetails, CustomerSearchResponse
from app.services.customers import get_customer_details, search_customers


# Router-kerroksen moduulikohtainen reititin: kiinnitetään main.py:ssä /api-polun alle (/api/customers).
router = APIRouter(
    prefix="/customers",
    tags=["customers"],
)


# Hakureitti palauttaa asiakkaat organisaation nimen tai ID:n perusteella;
# varsinaiset laitteet, sopimukset ja tiketit ladataan vasta yksittäisen asiakkaan kortilla.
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
    """Hakee asiakkaita tunnisteella tai organisaation nimellä."""

    normalized_query = q.strip()

    # Pelkkiä välilyöntejä sisältävää hakua ei hyväksytä.
    if not normalized_query:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Search query must not be empty.",
        )

    try:
        customers = search_customers(normalized_query)

    except psycopg.Error as error:
        # Tietokannan sisäisiä virhetietoja ei palauteta käyttäjälle.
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
        404: {
            "description": "Customer was not found",
        },
        503: {
            "description": "PostgreSQL is unavailable",
        },
    },
)
def get_customer(
    customer_id: str,
    as_of: date | None = Query(
        default=None,
        description="Reference date (YYYY-MM-DD) for agreement status",
    ),
) -> CustomerDetails:
    """Palauttaa asiakkaan perustiedot, laitteet, sopimukset ja tiketit."""

    try:
        # as_of mahdollistaa sopimusten voimassaolon tarkistamisen
        # myös tiettynä menneenä päivänä.
        customer = get_customer_details(customer_id, as_of=as_of)

    except psycopg.Error as error:
        # Tietokantavirhe palautetaan paljastamatta sisäisiä tietoja.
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

    # Pydantic tarkistaa, että tiedot vastaavat frontendille
    # määriteltyä CustomerDetails-vastausrakennetta.
    return CustomerDetails.model_validate(customer)