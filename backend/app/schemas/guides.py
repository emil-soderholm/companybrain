"""Pydantic models for support guide API responses."""

from datetime import date

from pydantic import BaseModel


class GuideVersionInfo(BaseModel):
    """Metadata for one revision of a support guide."""

    guide_id: str
    version: str
    status: str
    effective_from: date | None
    effective_until: date | None
    updated_at: date | None
    filename_slug: str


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
