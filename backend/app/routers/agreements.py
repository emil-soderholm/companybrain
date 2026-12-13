"""Support agreement HTTP endpoints."""

from datetime import date
from pathlib import Path

import psycopg
from fastapi import APIRouter, HTTPException, Query, Response, status

from app.schemas.agreements import AgreementDetails
from app.services.agreements import get_agreement_details, get_agreement_pdf

router = APIRouter(
    prefix="/agreements",
    tags=["agreements"],
)


def _safe_pdf_filename(raw_name: str, fallback_id: str) -> str:
    """Sanitize filename for Content-Disposition header."""
    candidate = Path(raw_name).name.replace('"', "").replace("\r", "").replace("\n", "").strip()
    return candidate or f"{fallback_id}.pdf"


@router.get(
    "/{agreement_id}",
    response_model=AgreementDetails,
    summary="Get support agreement details",
    responses={
        404: {"description": "Agreement was not found"},
        503: {"description": "PostgreSQL is unavailable"},
    },
)
def get_agreement(
    agreement_id: str,
    as_of: date | None = Query(
        default=None,
        description="Reference date (YYYY-MM-DD) for Current/Expired status",
    ),
) -> AgreementDetails:
    """Return agreement metadata and validity status."""
    try:
        agreement = get_agreement_details(agreement_id, as_of=as_of)
    except psycopg.Error as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Agreement data is temporarily unavailable.",
        ) from error

    if agreement is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agreement not found.",
        )

    return AgreementDetails.model_validate(agreement)


@router.get(
    "/{agreement_id}/pdf",
    summary="Download or view agreement PDF",
    responses={
        200: {"content": {"application/pdf": {}}, "description": "Agreement PDF file"},
        404: {"description": "Agreement was not found"},
        503: {"description": "PostgreSQL is unavailable"},
    },
)
def download_agreement_pdf(agreement_id: str) -> Response:
    """Stream the support agreement PDF stored in PostgreSQL."""
    try:
        pdf_record = get_agreement_pdf(agreement_id)
    except psycopg.Error as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Agreement data is temporarily unavailable.",
        ) from error

    if pdf_record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agreement not found.",
        )

    safe_name = _safe_pdf_filename(pdf_record["pdf_filename"], pdf_record["agreement_id"])
    return Response(
        content=pdf_record["pdf_bytes"],
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{safe_name}"',
            "Cache-Control": "private, max-age=300",
        },
    )
