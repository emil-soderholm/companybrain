"""Laptop HTTP endpoints."""

import psycopg
from fastapi import APIRouter, HTTPException, Query, status

from app.schemas.laptops import LaptopSearchResponse
from app.services.laptops import search_laptops


router = APIRouter(
    prefix="/laptops",
    tags=["laptops"],
)


@router.get(
    "",
    response_model=LaptopSearchResponse,
    summary="Search laptops",
    responses={
        503: {
            "description": "PostgreSQL is unavailable",
        },
    },
)
def get_laptops(
    q: str = Query(
        min_length=1,
        max_length=100,
        description=(
            "Device ID, serial number, manufacturer, model, or status"
        ),
        examples=["LT-1042"],
    ),
) -> LaptopSearchResponse:
    """Search laptops and return their owning customers."""
    normalized_query = q.strip()

    if not normalized_query:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Search query must not be empty.",
        )

    try:
        laptops = search_laptops(normalized_query)
    except psycopg.Error as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Laptop data is temporarily unavailable.",
        ) from error

    return LaptopSearchResponse(
        items=laptops,
        count=len(laptops),
    )