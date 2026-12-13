"""Pydantic models for RAG Ask Company Brain endpoint."""

from datetime import datetime

from pydantic import BaseModel, Field


# Kysymyspyyntö POST /api/ask -reitille. min_length=1 estää tyhjän pyynnön jo Pydantic-tasolla,
# ja max_length=1000 suojaa kielimallirajapintaa liian pitkiltä kehotteelta (prompt).
# Valinnainen as_of mahdollistaa testauksen historiallisilla päivämäärillä (esim. 2026-11-20).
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


# Yksi lähteisiin kytketty viite [1]..[n]: link-kentän avulla UI osaa avata suoraan
# viitatun sopimuksen, ohjeversion, laitteen tai tiketin lähteen varmistamista varten.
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


# Lopullinen RAG-vastausmalli: sisältää vastauksen, klikattavat lähteet sekä metatiedot
# käytetystä mallista ja providerista (extractive / ollama / gemini / openai).
class AskResponse(BaseModel):
    """Grounded RAG answer with source citations and provider metadata."""

    answer: str
    citations: list[AskCitation]
    provider: str
    model: str
    used_fallback: bool = False
