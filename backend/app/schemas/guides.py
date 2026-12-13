"""Pydantic models for support guide API responses."""

from datetime import date

from pydantic import BaseModel


# Yhden ohjeversion tiivistelmä: GuideDetails palauttaa listan kaikista ohjeen versioista,
# jotta web-käyttöliittymä voi tarjota versionvaihtajan (v1.0 archived / v2.0 published / v3.0 draft).
class GuideVersionInfo(BaseModel):
    """Metadata for one revision of a support guide."""

    guide_id: str
    version: str
    status: str
    # Vanhoilla tai pysyvillä ohjeilla alku-/loppupäivät voivat puuttua (None).
    effective_from: date | None
    effective_until: date | None
    updated_at: date | None
    filename_slug: str


# Hakutulosrivi: snippet (korostettu tekstiote) ja rank (FTS-osuuvuuspisteet) ovat None
# silloin kun ohjeet vain listataan ilman hakusanaa q.
class GuideSummary(BaseModel):
    """Support guide search result summary."""

    guide_id: str
    title: str
    version: str
    status: str
    effective_from: date | None
    effective_until: date | None
    updated_at: date | None
    filename_slug: str
    snippet: str | None = None
    rank: float | None = None


class GuideSearchResponse(BaseModel):
    """Response containing matching support guides and their count."""

    items: list[GuideSummary]
    count: int


# Täysi ohjevastaus sisältää Markdown-rungon (body_markdown) selaimessa renderöintiä varten
# sekä versionhistorian (versions).
class GuideDetails(BaseModel):
    """Full support guide content, metadata, and available revisions."""

    guide_id: str
    title: str
    version: str
    status: str
    effective_from: date | None
    effective_until: date | None
    updated_at: date | None
    filename_slug: str
    body_markdown: str
    versions: list[GuideVersionInfo]
