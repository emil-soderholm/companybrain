"""Pydantic models for RAG Ask Company Brain endpoint."""

from datetime import datetime

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    """Natural-language technician question submitted to POST /api/ask."""

    question: str = Field(
        min_length=1,
        max_length=1000,
        description="Natural-language support technician question",
        examples=[
            "Laptop LT-1042 will not start. Does the customer's agreement include a loan laptop, and who handles the request on Friday evening?"
        ],
    )
    as_of: datetime | None = Field(
        default=None,
        description="Optional ISO timestamp/date for agreement and policy lookup",
    )


class AskCitation(BaseModel):
    """Source record or passage cited in a generated RAG answer."""

    index: int
    source_type: str
    source_id: str
    title: str
    section: str | None = None
    version: str | None = None
    status: str | None = None
    link: str
    excerpt: str


class AskResponse(BaseModel):
    """Grounded RAG answer with source citations and provider metadata."""

    answer: str
    citations: list[AskCitation]
    provider: str
    model: str
    used_fallback: bool = False
