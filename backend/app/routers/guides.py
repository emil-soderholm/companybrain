"""Support guide HTTP endpoints."""

from datetime import date
from typing import Literal

import psycopg
from fastapi import APIRouter, HTTPException, Query, status

from app.schemas.guides import GuideDetails, GuideSearchResponse
from app.services.guides import get_guide_details, search_guides

# Tukiohjeiden HTTP-reititin (/api/guides).
router = APIRouter(
    prefix="/guides",
    tags=["guides"],
)


# Ohjelistaus ja PostgreSQL-täystekstihaku (FTS).
# status-suodatin on oletuksena "published", jotta tavalliset haut eivät näytä vahingossa
# vanhentuneita (archived) tai julkaisemattomia luonnoksia (draft, esim. v3.0 Office C).
@router.get(
    "",
    response_model=GuideSearchResponse,
    summary="Search or list support guides",
    responses={
        503: {"description": "PostgreSQL is unavailable"},
    },
)
def get_guides(
    q: str | None = Query(
        default=None,
        max_length=100,
        description="Keyword or full-text search query",
        examples=["loan"],
    ),
    status_filter: Literal["published", "archived", "draft", "all"] = Query(
        default="published",
        alias="status",
        description="Filter by guide revision status (defaults to published)",
    ),
) -> GuideSearchResponse:
    """Search support guides using PostgreSQL Full-Text Search."""
    normalized_query: str | None = None
    if q is not None:
        normalized_query = q.strip()
        # Tyhjä merkkijono q="   " hylätään (422), mutta kokonaan puuttuva q=None listaa kaikki ohjeet.
        if not normalized_query:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Search query must not be empty.",
            )

    try:
        items = search_guides(query=normalized_query, guide_status=status_filter)
    except psycopg.Error as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Support guide data is temporarily unavailable.",
        ) from error

    return GuideSearchResponse(
        items=items,
        count=len(items),
    )


# Hakee yksittäisen ohjeen joko ID:llä (GUIDE-101) tai Markdown-tiedostonimellä (after-hours-support.md).
# Tiedostonimituki tarvitaan suoraan siksi, että ohjeiden sisäiset Markdown-linkit käyttävät .md-polkuja.
@router.get(
    "/{guide_ref}",
    response_model=GuideDetails,
    summary="Get support guide content and version history",
    responses={
        404: {"description": "Support guide was not found"},
        503: {"description": "PostgreSQL is unavailable"},
    },
)
def get_guide(
    guide_ref: str,
    version: str | None = Query(
        default=None,
        description="Optional specific version (e.g. 1.0, 2.0, 3.0)",
    ),
    as_of: date | None = Query(
        default=None,
        description="Optional effective date (YYYY-MM-DD) for historical lookups",
    ),
) -> GuideDetails:
    """Return a support guide by guide ID or filename slug."""
    try:
        guide = get_guide_details(guide_ref, version=version, as_of=as_of)
    except psycopg.Error as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Support guide data is temporarily unavailable.",
        ) from error

    if guide is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Support guide not found.",
        )

    return GuideDetails.model_validate(guide)
