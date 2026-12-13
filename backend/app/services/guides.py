"""Database queries and PostgreSQL Full-Text Search for support guides."""

import re
from datetime import date
from pathlib import Path
from typing import Any

from psycopg.rows import dict_row

from app.services.database import get_connection

_GUIDE_SELECT_COLUMNS = """
    guide_id,
    title,
    version,
    status,
    effective_from,
    effective_until,
    updated_at,
    filename_slug
"""

GUIDE_VERSIONS_SQL = f"""
    SELECT
        {_GUIDE_SELECT_COLUMNS}
    FROM guides
    WHERE guide_id = %s
    ORDER BY version DESC
"""

GUIDE_BY_SLUG_SQL = f"""
    SELECT
        {_GUIDE_SELECT_COLUMNS},
        body_markdown
    FROM guides
    WHERE LOWER(filename_slug) = LOWER(%s)
       OR LOWER(filename_slug) = LOWER(%s)
    LIMIT 1
"""

GUIDE_BY_ID_EXACT_VERSION_SQL = f"""
    SELECT
        {_GUIDE_SELECT_COLUMNS},
        body_markdown
    FROM guides
    WHERE UPPER(guide_id) = UPPER(%s)
      AND version = %s
    LIMIT 1
"""

GUIDE_BY_ID_AS_OF_SQL = f"""
    SELECT
        {_GUIDE_SELECT_COLUMNS},
        body_markdown
    FROM guides
    WHERE UPPER(guide_id) = UPPER(%s)
      AND status IN ('published', 'archived')
      AND effective_from IS NOT NULL
      AND effective_from <= %s
      AND (effective_until IS NULL OR effective_until >= %s)
    ORDER BY effective_from DESC, version DESC
    LIMIT 1
"""

GUIDE_BY_ID_DEFAULT_SQL = f"""
    SELECT
        {_GUIDE_SELECT_COLUMNS},
        body_markdown
    FROM guides
    WHERE UPPER(guide_id) = UPPER(%s)
    ORDER BY
        CASE status
            WHEN 'published' THEN 0
            WHEN 'archived' THEN 1
            ELSE 2
        END,
        version DESC
    LIMIT 1
"""


def _make_excerpt(body_markdown: str, max_len: int = 140) -> str | None:
    """Create a plain-text preview excerpt from Markdown body content."""
    lines = [
        line.strip()
        for line in body_markdown.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    if not lines:
        return None
    joined = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", " ".join(lines))
    joined = re.sub(r"[*_`]+", "", joined)
    joined = re.sub(r"\s+", " ", joined).strip()
    if len(joined) <= max_len:
        return joined
    return joined[: max_len - 3].rstrip() + "..."


def search_guides(
    query: str | None = None,
    guide_status: str = "published",
) -> list[dict[str, Any]]:
    """Search support guides via PostgreSQL FTS or list guides by status."""
    normalized_query = query.strip() if query is not None else None
    status_clause = "" if guide_status == "all" else "AND status = %s"

    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            if not normalized_query:
                where_sql = "" if guide_status == "all" else "WHERE status = %s"
                sql = f"""
                    SELECT
                        {_GUIDE_SELECT_COLUMNS},
                        body_markdown
                    FROM guides
                    {where_sql}
                    ORDER BY title ASC, guide_id ASC, version DESC
                    LIMIT 50
                """
                params: tuple[Any, ...] = () if guide_status == "all" else (guide_status,)
                cursor.execute(sql, params)
                rows = cursor.fetchall()
                results: list[dict[str, Any]] = []
                for row in rows:
                    item = dict(row)
                    body = item.pop("body_markdown", "")
                    item["snippet"] = _make_excerpt(body)
                    item["rank"] = None
                    results.append(item)
                return results

            like_pattern = f"%{normalized_query}%"
            sql = f"""
                SELECT
                    {_GUIDE_SELECT_COLUMNS},
                    ts_headline(
                        'english',
                        body_markdown,
                        websearch_to_tsquery('english', %s),
                        'MaxWords=24, MinWords=8'
                    ) AS snippet,
                    ts_rank(
                        search_vector,
                        websearch_to_tsquery('english', %s)
                    )::float AS rank
                FROM guides
                WHERE (
                    search_vector @@ websearch_to_tsquery('english', %s)
                    OR title ILIKE %s
                    OR guide_id ILIKE %s
                )
                {status_clause}
                ORDER BY rank DESC, title ASC, version DESC
                LIMIT 50
            """
            params_list: list[Any] = [
                normalized_query,
                normalized_query,
                normalized_query,
                like_pattern,
                like_pattern,
            ]
            if guide_status != "all":
                params_list.append(guide_status)

            cursor.execute(sql, tuple(params_list))
            rows = cursor.fetchall()
            results = []
            for row in rows:
                item = dict(row)
                if item.get("snippet"):
                    item["snippet"] = re.sub(r"</?b>", "", item["snippet"]).strip()
                results.append(item)
            return results


def get_guide_details(
    guide_ref: str,
    version: str | None = None,
    as_of: date | None = None,
) -> dict[str, Any] | None:
    """Fetch a support guide by guide_id or filename slug plus its version history."""
    cleaned_ref = Path(guide_ref.strip()).name if "/" in guide_ref else guide_ref.strip()
    if not cleaned_ref:
        return None

    slug_with_ext = cleaned_ref if cleaned_ref.lower().endswith(".md") else f"{cleaned_ref}.md"

    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            row = None
            if version is None and as_of is None:
                cursor.execute(GUIDE_BY_SLUG_SQL, (cleaned_ref, slug_with_ext))
                row = cursor.fetchone()

            if row is None:
                if version is not None:
                    cursor.execute(GUIDE_BY_ID_EXACT_VERSION_SQL, (cleaned_ref, version.strip()))
                    row = cursor.fetchone()
                elif as_of is not None:
                    cursor.execute(GUIDE_BY_ID_AS_OF_SQL, (cleaned_ref, as_of, as_of))
                    row = cursor.fetchone()
                else:
                    cursor.execute(GUIDE_BY_ID_DEFAULT_SQL, (cleaned_ref,))
                    row = cursor.fetchone()

            if row is None:
                return None

            cursor.execute(GUIDE_VERSIONS_SQL, (row["guide_id"],))
            versions = cursor.fetchall()

    result = dict(row)
    result["versions"] = [dict(v) for v in versions]
    return result
