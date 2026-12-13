"""Hybrid SQL + PostgreSQL Full-Text Search RAG retriever and orchestrator (CB-16)."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from psycopg.rows import dict_row

from app.services.agreements import HELSINKI_TZ, compute_agreement_status
from app.services.database import get_connection
from app.services.llm_client import generate_rag_answer

# Yleissanat (stop words) suodatetaan pois ennen PostgreSQL-täystekstihakua,
# jottei OR-yhdistetty kysely täyty merkityksettömistä apuverbeistä ja pronomineista.
_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "brain", "by", "can", "company",
    "could", "current", "currently", "customer", "customers", "do", "does", "for",
    "from", "have", "how", "i", "if", "in", "include", "includes", "is", "it",
    "its", "me", "my", "need", "needs", "not", "now", "of", "on", "or", "our",
    "please", "right", "should", "tell", "that", "the", "their", "them", "they",
    "this", "to", "us", "we", "what", "when", "where", "which", "who", "will",
    "with", "would",
}

# Synonyymivihjeet: teknikon arkikielinen kysymys (esim. "Friday evening") laajennetaan
# hakemaan myös ohjeiden terminologiaa ("after-hours", "duty", "loan", "pickup").
_AFTER_HOURS_HINTS = {
    "after", "after-hours", "duty", "evening", "friday", "night", "outside",
    "saturday", "sunday", "urgent", "weekend",
}

_LOAN_HINTS = {
    "available", "borrow", "inventory", "loan", "loaner", "pickup", "spare",
    "stock", "unit",
}

# Sanat, jotka viittaavat salaisiin tietoihin (kuten Wi-Fi-salasana tai PIN);
# näitä ei koskaan ole ohjeissa, joten RAG estää harhaosumat yleissanoilla (esim. "office").
_UNANSWERABLE_SECRET_TERMS = {"password", "passcode", "pin", "ssid"}

# Sopimusosioiden tärkeysjärjestys varmistaa, että lainakoneoikeus ja päivystys ohittavat
# geneerisen "Agreement details" -osion kun konteksti-ikkunaa rajataan.
_AGREEMENT_SECTION_PRIORITY = {
    "Loan laptop coverage": 0,
    "After-hours handling": 1,
    "Staffed support hours": 2,
    "Agreement details": 3,
}


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            ordered.append(item)
    return ordered


def extract_entities(question: str) -> dict[str, list[str]]:
    """Extract normalized Company Brain identifiers from a natural-language question."""
    # Kurssin RAG-ohjeen mukaisesti tarkat tunnisteet (LT-*, CUST-*, HD-*, AGR-*) poimitaan
    # regexillä ja normalisoidaan isoiksi kirjaimiksi tarkkaa SQL-hakua varten ennen FTS-hakua.
    upper = question.upper()
    return {
        "device_ids": _dedupe_preserve_order(re.findall(r"\bLT-\d+\b", upper)),
        "customer_ids": _dedupe_preserve_order(re.findall(r"\bCUST-\d+\b", upper)),
        "ticket_ids": _dedupe_preserve_order(re.findall(r"\bHD-\d+\b", upper)),
        "agreement_ids": _dedupe_preserve_order(re.findall(r"\bAGR-[A-Z0-9-]+\b", upper)),
    }


def build_fts_or_query(question: str) -> str:
    """Convert a conversational question into an OR-joined PostgreSQL websearch query."""
    # Poistetaan ensin tarkat laite-/tikettitunnisteet koska ne haetaan erikseen SQL:llä eivätkä esiinny ohjeissa.
    # Pelkkä AND-haku palauttaisi 0 tulosta pitkissä kysymyksissä, joten avainsanat yhdistetään OR:lla.
    cleaned = re.sub(r"\b(?:LT|CUST|HD)-\d+\b", " ", question, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bAGR-[A-Z0-9-]+\b", " ", cleaned, flags=re.IGNORECASE)
    tokens = re.findall(r"[A-Za-z0-9-]+", cleaned.lower())

    keywords = [
        tok for tok in tokens
        if len(tok) >= 2 and tok not in _STOP_WORDS
    ]

    token_set = set(tokens)
    if token_set & _AFTER_HOURS_HINTS:
        keywords.extend(["after-hours", "duty"])
    if token_set & _LOAN_HINTS:
        keywords.extend(["loan", "pickup"])

    unique_keywords = _dedupe_preserve_order(keywords)[:14]
    return " OR ".join(unique_keywords)


def is_draft_question(question: str) -> bool:
    """Return True only when the technician explicitly asks about a draft or proposed policy."""
    # Luonnosohjeet (esim. v3.0 Office C) pidetään piilossa normaalissa RAG-haussa, ellei teknikko
    # nimenomaisesti kysy luonnoksesta, ehdotuksesta tai Office C:stä.
    lowered = question.lower()
    return any(
        marker in lowered
        for marker in ("draft", "proposed", "proposal", "office c", "v3", "version 3")
    )


def _make_excerpt(text: str, max_len: int = 180) -> str:
    compact = " ".join(text.split())
    if len(compact) <= max_len:
        return compact
    return compact[: max_len - 3].rstrip() + "..."


# Lisää uuden todistelohkon deduplikoidusti: samaa lähdettä ja osiota ei lisätä kahdesti,
# vaikka siihen päädyttäisiin sekä suoran tunnisteen että FTS-haun kautta.
def _add_block(
    blocks: list[dict[str, Any]],
    seen_keys: set[tuple[str, str, str | None]],
    *,
    source_type: str,
    source_id: str,
    title: str,
    link: str,
    content: str,
    section: str | None = None,
    version: str | None = None,
    status: str | None = None,
) -> None:
    key = (source_type, source_id, section)
    if key in seen_keys:
        return
    seen_keys.add(key)
    blocks.append(
        {
            "source_type": source_type,
            "source_id": source_id,
            "title": title,
            "section": section,
            "version": version,
            "status": status,
            "link": link,
            "content": content,
            "excerpt": _make_excerpt(content),
        }
    )


def retrieve_evidence(question: str, as_of: datetime | None = None) -> list[dict[str, Any]]:
    """Retrieve grounded records, agreement passages, guide chunks, and handovers."""
    ref_date: date = (
        as_of.astimezone(HELSINKI_TZ).date()
        if as_of and as_of.tzinfo
        else (as_of.date() if as_of else datetime.now(HELSINKI_TZ).date())
    )

    entities = extract_entities(question)
    fts_query = build_fts_or_query(question)
    lowered_question = question.lower()
    question_tokens = set(re.findall(r"[a-z0-9-]+", lowered_question))
    explicit_draft_ask = is_draft_question(question)

    blocks: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str, str | None]] = set()
    resolved_customer_ids: list[str] = list(entities["customer_ids"])
    resolved_ticket_ids: list[str] = list(entities["ticket_ids"])
    has_open_loan_ticket = False

    # Tärkeä järjestys (steps 1..8): kriittisimmät tarkat faktat (laite, avoin tiketti/handover,
    # voimassa oleva sopimus, lainavarastosnapshot) kerätään ensin, jotta kymmenen lohkon (blocks[:10])
    # kontekstikatto ei koskaan leikkaa pois esim. lainavarastovaroitusta ohjechunkkien tieltä.
    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            # Haetaan enintään 2 laitteen tikettiä priorisoiden avoimet (open) tiketit ensimmäisiksi,
            # jotta ajankohtainen perjantai-illan vika (HD-230) nousee vanhojen ratkaistujen ohi.
            for device_id in entities["device_ids"]:
                cursor.execute(
                    """
                    SELECT
                        l.device_id, l.customer_id, c.organisation_name,
                        l.manufacturer, l.model, l.serial_number,
                        l.operating_system, l.site, l.status
                    FROM laptops l
                    JOIN customers c ON c.customer_id = l.customer_id
                    WHERE l.device_id = %s
                    """,
                    (device_id,),
                )
                laptop = cursor.fetchone()
                if laptop is not None:
                    if laptop["customer_id"] not in resolved_customer_ids:
                        resolved_customer_ids.append(laptop["customer_id"])
                    _add_block(
                        blocks,
                        seen_keys,
                        source_type="laptop",
                        source_id=laptop["device_id"],
                        title=f"{laptop['device_id']} — {laptop['manufacturer']} {laptop['model']}",
                        link=f"/devices/{laptop['device_id']}",
                        status=laptop["status"],
                        content=(
                            f"Laptop {laptop['device_id']} ({laptop['manufacturer']} {laptop['model']}, "
                            f"status: {laptop['status']}, site: {laptop['site']}) belongs to "
                            f"{laptop['organisation_name']} ({laptop['customer_id']})."
                        ),
                    )
                    cursor.execute(
                        """
                        SELECT ticket_id, title, description, status
                        FROM support_tickets
                        WHERE device_id = %s
                        ORDER BY CASE status WHEN 'open' THEN 0 ELSE 1 END, opened_at DESC
                        LIMIT 2
                        """,
                        (device_id,),
                    )
                    for ticket in cursor.fetchall():
                        if ticket["ticket_id"] not in resolved_ticket_ids:
                            resolved_ticket_ids.append(ticket["ticket_id"])
                        if ticket["status"] == "open" and "loan" in ticket["description"].lower():
                            has_open_loan_ticket = True

            # 2. Exact ticket lookups + shift handovers
            for ticket_id in resolved_ticket_ids:
                cursor.execute(
                    """
                    SELECT
                        t.ticket_id, t.customer_id, c.organisation_name, t.device_id,
                        t.opened_at, t.title, t.description, t.status, t.resolution
                    FROM support_tickets t
                    JOIN customers c ON c.customer_id = t.customer_id
                    WHERE t.ticket_id = %s
                    """,
                    (ticket_id,),
                )
                ticket = cursor.fetchone()
                if ticket is not None:
                    if ticket["customer_id"] not in resolved_customer_ids:
                        resolved_customer_ids.append(ticket["customer_id"])
                    if ticket["status"] == "open" and "loan" in ticket["description"].lower():
                        has_open_loan_ticket = True
                    device_note = f"device {ticket['device_id']}" if ticket["device_id"] else "no linked device"
                    res_note = f" Resolution: {ticket['resolution']}" if ticket["resolution"] else ""
                    _add_block(
                        blocks,
                        seen_keys,
                        source_type="ticket",
                        source_id=ticket["ticket_id"],
                        title=f"{ticket['ticket_id']}: {ticket['title']}",
                        link=f"/tickets/{ticket['ticket_id']}",
                        status=ticket["status"],
                        content=(
                            f"Ticket {ticket['ticket_id']} ({ticket['status']}, {device_note}, "
                            f"customer {ticket['organisation_name']} {ticket['customer_id']}): "
                            f"{ticket['description']}{res_note}"
                        ),
                    )

                cursor.execute(
                    """
                    SELECT source_filename, recorded_at, note_text
                    FROM shift_handovers
                    WHERE ticket_id = %s
                    ORDER BY recorded_at DESC
                    """,
                    (ticket_id,),
                )
                for handover in cursor.fetchall():
                    _add_block(
                        blocks,
                        seen_keys,
                        source_type="handover",
                        source_id=ticket_id,
                        title=f"Shift handover ({handover['source_filename']})",
                        link=f"/tickets/{ticket_id}",
                        status="active",
                        content=handover["note_text"],
                    )

            # 3. Customer name fallback if no customer_id was extracted yet
            if not resolved_customer_ids:
                cursor.execute("SELECT customer_id, organisation_name FROM customers")
                for cust in cursor.fetchall():
                    if cust["organisation_name"].lower() in lowered_question:
                        resolved_customer_ids.append(cust["customer_id"])

            # Poimitaan mukaan vain aktiivinen sopimus tarkastuspäivänä (ref_date) ja suodatetaan
            # yksittäinen "Agreement details" -tiivistelmä pois jos tarkemmat osiot löytyivät.
            # 4. Active customer agreements on ref_date
            for customer_id in resolved_customer_ids:
                cursor.execute(
                    """
                    SELECT agreement_id, title, support_plan, valid_from, valid_until
                    FROM agreements
                    WHERE customer_id = %s
                      AND valid_from <= %s
                      AND valid_until >= %s
                    ORDER BY valid_until DESC
                    LIMIT 1
                    """,
                    (customer_id, ref_date, ref_date),
                )
                active_agr = cursor.fetchone()
                if active_agr is None:
                    continue

                cursor.execute(
                    """
                    SELECT
                        source_id, version, document_title, section_title,
                        source_link, content
                    FROM document_chunks
                    WHERE source_type = 'agreement'
                      AND source_id = %s
                    ORDER BY chunk_index ASC
                    """,
                    (active_agr["agreement_id"],),
                )
                agr_chunks = sorted(
                    cursor.fetchall(),
                    key=lambda row: _AGREEMENT_SECTION_PRIORITY.get(row["section_title"], 99),
                )
                for chunk in agr_chunks:
                    if chunk["section_title"] == "Agreement details" and len(agr_chunks) > 1:
                        continue
                    _add_block(
                        blocks,
                        seen_keys,
                        source_type="agreement",
                        source_id=chunk["source_id"],
                        title=chunk["document_title"],
                        section=chunk["section_title"],
                        version=chunk["version"],
                        status="Current",
                        link=chunk["source_link"],
                        content=chunk["content"],
                    )

            # 5. Explicitly referenced agreement IDs
            for agr_id in entities["agreement_ids"]:
                cursor.execute(
                    "SELECT valid_from, valid_until FROM agreements WHERE agreement_id = %s",
                    (agr_id,),
                )
                agr_meta = cursor.fetchone()
                if agr_meta is None:
                    continue
                agr_status = compute_agreement_status(
                    agr_meta["valid_from"],
                    agr_meta["valid_until"],
                    ref_date,
                )
                cursor.execute(
                    """
                    SELECT
                        source_id, version, document_title, section_title,
                        source_link, content
                    FROM document_chunks
                    WHERE source_type = 'agreement'
                      AND source_id = %s
                    ORDER BY chunk_index ASC
                    """,
                    (agr_id,),
                )
                for chunk in cursor.fetchall():
                    if chunk["section_title"] == "Agreement details":
                        continue
                    _add_block(
                        blocks,
                        seen_keys,
                        source_type="agreement",
                        source_id=chunk["source_id"],
                        title=chunk["document_title"],
                        section=chunk["section_title"],
                        version=chunk["version"],
                        status=agr_status,
                        link=chunk["source_link"],
                        content=chunk["content"],
                    )

            # 6. Loan inventory snapshot caveat when loan/stock/pickup context is relevant
            if (question_tokens & _LOAN_HINTS) or has_open_loan_ticket:
                cursor.execute(
                    """
                    SELECT loan_device_id, model, pickup_site, status, last_checked_at
                    FROM loan_inventory
                    ORDER BY loan_device_id
                    """
                )
                inv_rows = cursor.fetchall()
                if inv_rows:
                    summary_parts = [
                        f"{row['loan_device_id']} ({row['model']}, {row['pickup_site']}: {row['status']})"
                        for row in inv_rows
                    ]
                    checked_at = max(row["last_checked_at"] for row in inv_rows).isoformat()
                    _add_block(
                        blocks,
                        seen_keys,
                        source_type="loan_inventory",
                        source_id="LOAN-INVENTORY",
                        title="Loan inventory snapshot",
                        link="/devices",
                        status="snapshot",
                        content=(
                            f"Earlier loan stock snapshot recorded at {checked_at}: "
                            + "; ".join(summary_parts)
                            + ". Availability must be confirmed with the Service Desk or duty technician before promising pickup."
                        ),
                    )

            # Julkaistut ohjepalat haetaan PostgreSQL FTS:llä (LIMIT 4), ja historiallisessa
            # as_of-kyselyssä sallitaan myös kyseisenä päivänä voimassa ollut arkistoitu versio.
            # 7. Published guide chunks via PostgreSQL FTS (+ historical archived if as_of provided)
            if fts_query:
                if as_of is not None:
                    guide_sql = """
                        SELECT
                            source_id, version, document_title, section_title,
                            status, source_link, content,
                            ts_rank(search_vector, websearch_to_tsquery('english', %s))::float AS rank
                        FROM document_chunks
                        WHERE source_type = 'guide'
                          AND (
                              status = 'published'
                              OR (
                                  status = 'archived'
                                  AND valid_from IS NOT NULL
                                  AND valid_from <= %s
                                  AND (valid_until IS NULL OR valid_until >= %s)
                              )
                          )
                          AND search_vector @@ websearch_to_tsquery('english', %s)
                        ORDER BY
                            CASE status WHEN 'published' THEN 0 ELSE 1 END,
                            rank DESC,
                            chunk_index ASC
                        LIMIT 4
                    """
                    guide_params: tuple[Any, ...] = (fts_query, ref_date, ref_date, fts_query)
                else:
                    guide_sql = """
                        SELECT
                            source_id, version, document_title, section_title,
                            status, source_link, content,
                            ts_rank(search_vector, websearch_to_tsquery('english', %s))::float AS rank
                        FROM document_chunks
                        WHERE source_type = 'guide'
                          AND status = 'published'
                          AND search_vector @@ websearch_to_tsquery('english', %s)
                        ORDER BY rank DESC, chunk_index ASC
                        LIMIT 4
                    """
                    guide_params = (fts_query, fts_query)

                cursor.execute(guide_sql, guide_params)
                # Pelkkä satunnainen yleisohje-osuma hylätään (rank < 0.05) jos kysymyksessä ei ole
                # laite- tai asiakastunnistetta, mikä ehkäisee epäolennaisten ohjeiden vuotamisen.
                for chunk in cursor.fetchall():
                    if not entities["device_ids"] and not resolved_customer_ids and chunk["rank"] < 0.05:
                        continue
                    _add_block(
                        blocks,
                        seen_keys,
                        source_type="guide",
                        source_id=chunk["source_id"],
                        title=chunk["document_title"],
                        section=chunk["section_title"],
                        version=chunk["version"],
                        status=chunk["status"],
                        link=chunk["source_link"],
                        content=chunk["content"],
                    )

                # 8. Explicit draft lookup (ONLY when technician asks about a draft / Office C)
                if explicit_draft_ask:
                    cursor.execute(
                        """
                        SELECT
                            source_id, version, document_title, section_title,
                            status, source_link, content,
                            ts_rank(search_vector, websearch_to_tsquery('english', %s))::float AS rank
                        FROM document_chunks
                        WHERE source_type = 'guide'
                          AND status = 'draft'
                          AND search_vector @@ websearch_to_tsquery('english', %s)
                        ORDER BY rank DESC, chunk_index ASC
                        LIMIT 2
                        """,
                        (fts_query, fts_query),
                    )
                    for chunk in cursor.fetchall():
                        # Merkitään sisältö selkeällä UNPUBLISHED DRAFT -leimalla, jotta sekä LLM
                        # että extractive-vastaaja kertovat sen olevan vasta ehdotus eikä voimassa.
                        _add_block(
                            blocks,
                            seen_keys,
                            source_type="guide",
                            source_id=chunk["source_id"],
                            title=chunk["document_title"],
                            section=chunk["section_title"],
                            version=chunk["version"],
                            status="draft",
                            link=chunk["source_link"],
                            content=f"UNPUBLISHED DRAFT (NOT IN FORCE): {chunk['content']}",
                        )

    # Guard against unanswerable secret/credential questions matching generic words (e.g. "office")
    # Jos kysymys koskee salasanaa tai PIN-koodia eikä mikään löytynyt lähde mainitse sanaa,
    # tyhjennetään todistelista kokonaan jotta vastaus kieltäytyy rehellisesti hallusinoimisen sijaan.
    requested_secret_terms = question_tokens & _UNANSWERABLE_SECRET_TERMS
    if requested_secret_terms and not any(
        any(term in block["content"].lower() for term in requested_secret_terms)
        for block in blocks
    ):
        return []

    # Rajoitetaan konteksti enintään 10 lohkoon ja numeroidaan vasta lopussa [1]..[n],
    # jotta numerot vastaavat suoraan vastauksen leipätekstin viitteitä.
    capped = blocks[:10]
    for idx, block in enumerate(capped, start=1):
        block["index"] = idx
    return capped


def answer_question(question: str, as_of: datetime | None = None) -> dict[str, Any]:
    """Retrieve relevant evidence and generate a cited RAG response."""
    # Jos todisteita ei löydy, kielimallia ei kutsuta lainkaan (säästää kustannuksia/viivettä
    # ja estää tehokkaasti kielimallin keksimät hallusinaatiot).
    evidence = retrieve_evidence(question, as_of=as_of)
    if not evidence:
        return {
            "answer": (
                "The available Company Brain records do not contain enough information "
                "to answer this question."
            ),
            "citations": [],
            "provider": "none",
            "model": "retrieval-only",
            "used_fallback": False,
        }

    answer_text, provider, model, used_fallback = generate_rag_answer(question, evidence)
    citations = [
        {
            "index": block["index"],
            "source_type": block["source_type"],
            "source_id": block["source_id"],
            "title": block["title"],
            "section": block["section"],
            "version": block["version"],
            "status": block["status"],
            "link": block["link"],
            "excerpt": block["excerpt"],
        }
        for block in evidence
    ]
    return {
        "answer": answer_text,
        "citations": citations,
        "provider": provider,
        "model": model,
        "used_fallback": used_fallback,
    }
