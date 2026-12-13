"""Laptop HTTP endpoints."""

import psycopg
from fastapi import APIRouter, HTTPException, Query, status

from app.schemas.laptops import LaptopDetails, LaptopSearchResponse
from app.services.laptops import get_laptop_details, search_laptops


# Reititin kiinnitetään polkuun /api/laptops (OpenAPI-ryhmittely "laptops").
router = APIRouter(
    prefix="/laptops",
    tags=["laptops"],
)


# Laitteiden haku toimii laitetunnuksella, sarjanumerolla, valmistajalla, mallilla tai tilalla.
# Yksityiskohdat (kuten tikettihistoria) haetaan vasta kun teknikko avaa tietyn laitteen.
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

    # Pelkkien välilyöntien lähettäminen estyy HTTP 422 -virheellä ennen tietokantakyselyä.
    if not normalized_query:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Search query must not be empty.",
        )

    try:
        laptops = search_laptops(normalized_query)
    except psycopg.Error as error:
        # Tietokantavirhe muutetaan siistiksi 503-vastaukseksi ilman sisäisiä SQL-yksityiskohtia.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Laptop data is temporarily unavailable.",
        ) from error

    return LaptopSearchResponse(
        items=laptops,
        count=len(laptops),
    )

# Yksittäisen laitteen näkymä (esim. LT-1042): palauttaa omistavan asiakkaan ja laitteen tiketit.
@router.get(
    "/{device_id}",
    response_model=LaptopDetails,
    summary="Get laptop details",
    responses={
        404: {
            "description": "Laptop was not found",
        },
        503: {
            "description": "PostgreSQL is unavailable",
        },
    },
)
def get_laptop(device_id: str) -> LaptopDetails:
    """Return a laptop, its owning customer, and linked tickets."""
    try:
        laptop = get_laptop_details(device_id)
    except psycopg.Error as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Laptop data is temporarily unavailable.",
        ) from error

    if laptop is None:
        # Jos laitetta ei löydy, palautetaan 404 jotta UI voi näyttää selkeän "ei löytynyt" -ilmoituksen.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Laptop not found.",
        )

    # Pydantic varmistaa vastauksen tyypityksen ennen JSON-muunnosta.
    return LaptopDetails.model_validate(laptop)