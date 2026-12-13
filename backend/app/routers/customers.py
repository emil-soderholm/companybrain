"""Customer HTTP endpoints."""

from datetime import date

import psycopg
from fastapi import APIRouter, HTTPException, Query, status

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
    """Return a customer record with agreements, laptops, and support tickets."""
    try:
        customer = get_customer_details(customer_id, as_of=as_of)
    except psycopg.Error as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Customer data is temporarily unavailable.",
        ) from error

    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer not found.",
        )

    return CustomerDetails.model_validate(customer)
