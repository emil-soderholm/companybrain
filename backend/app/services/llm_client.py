"""Multi-provider LLM client and grounded prompt builder for RAG (CB-17)."""

from __future__ import annotations

from typing import Any

import httpx

from app.config import Settings, get_settings

# Tiukka järjestelmäkehote (system prompt) pakottaa kielimallin vastaamaan vain annetuista
# numeroiduista todistelohkoista [1]..[n], merkitsemään draft-luonnokset ei-voimassaoleviksi,
# huomioimaan lainavaraston tilannekuvaepävarmuuden ja kieltäytymään jos todisteita ei ole.
GROUNDING_SYSTEM_PROMPT = """You are Company Brain, an internal support assistant for Ember Island IT Services.
Answer the technician's question using ONLY the numbered evidence blocks provided below.

Rules:
1. Cite every factual claim inline using the bracketed block numbers, e.g. [1], [2].
2. Never invent facts, device IDs, customer details, pickup times, or policies not present in the evidence.
3. If an evidence block is labeled UNPUBLISHED DRAFT (NOT IN FORCE), explicitly state that it is only a draft proposal and is not currently in effect; follow the published policy instead.
4. If the evidence includes a loan inventory snapshot or shift handover stating that availability is an earlier snapshot or must still be confirmed, explicitly remind the technician that live availability and pickup still need confirmation before promising anything to the customer.
5. If the evidence does not answer the question, state clearly that the available Company Brain records do not contain that information."""


# Yhtenäinen poikkeusluokka estää httpx-verkkovirheiden raakatekstien (kuten URL tai API-avain)
# vuotamisen ylöspäin; router kääntää tämän poikkeuksen siistiksi HTTP 503 -vastaukseksi.
class LLMServiceError(RuntimeError):
    """Raised when the configured LLM provider fails or is misconfigured."""


# Kokoaa haetut todisteet kielimallille selkeästi otsikoituna ([1] TYYPPI | ID | osio | versio),
# jotta malli pystyy viittaamaan lähteisiin oikeilla hakasulkunumeroilla.
def _format_evidence_prompt(question: str, evidence_blocks: list[dict[str, Any]]) -> str:
    """Format numbered evidence passages and the technician question for the LLM."""
    lines = ["Evidence passages:"]
    for block in evidence_blocks:
        meta_parts = [block["source_type"].upper(), block["source_id"]]
        if block.get("section"):
            meta_parts.append(block["section"])
        if block.get("version"):
            meta_parts.append(f"v{block['version']}")
        if block.get("status"):
            meta_parts.append(block["status"])
        header = f"[{block['index']}] {block['title']} ({' | '.join(meta_parts)})"
        lines.append(f"{header}\n{block['content']}")
    lines.append(f"\nTechnician question: {question}")
    return "\n\n".join(lines)


# Deterministinen offline-varmistus (extractive): koostaa vastauksen suoraan haetuista lohkoista
# ilman ulkoista kielimallipalvelinta. Valittu LXC 2:n tuotanto-oletukseksi (512 MiB RAM ei mahdu
# Ollama-malleja ajamaan, eikä sovellus näin riipu pakollisesta ulkoisesta API-avaimesta).
def _build_extractive_answer(evidence_blocks: list[dict[str, Any]]) -> str:
    """Build a deterministic grounded answer directly from retrieved evidence blocks."""
    if not evidence_blocks:
        return "The available Company Brain records do not contain enough information to answer this question."

    statements: list[str] = []
    has_snapshot_caveat = False

    for block in evidence_blocks:
        idx = block["index"]
        source_type = block["source_type"]
        content = " ".join(block["content"].split())

        if source_type in {"loan_inventory", "handover"}:
            has_snapshot_caveat = True

        if block.get("status") == "draft":
            statements.append(
                f"Note: {block['title']} (v{block.get('version', '?')}) is an unpublished draft and is not in force: {content} [{idx}]"
            )
        else:
            statements.append(f"{content} [{idx}]")

    if has_snapshot_caveat:
        statements.append(
            "Confirmation required: available stock is based on an earlier snapshot, so the duty technician or Service Desk must confirm live availability and pickup before promising a time."
        )

    return "\n".join(statements)


# Paikallinen Ollama (/api/chat) kurssin vinkkimateriaalin mukaisesti; matala temperature (0.1)
# vähentää hallusinaatioita ja pitää viittaukset uskollisina lähdetekstille.
def _call_ollama(user_prompt: str, settings: Settings) -> tuple[str, str]:
    url = f"{settings.ollama_base_url.rstrip('/')}/api/chat"
    payload = {
        "model": settings.ollama_model,
        "messages": [
            {"role": "system", "content": GROUNDING_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "stream": False,
        "options": {"temperature": 0.1},
    }
    try:
        with httpx.Client(timeout=settings.llm_timeout_seconds) as client:
            response = client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
        text = data["message"]["content"].strip()
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        raise LLMServiceError("Ollama language model request failed.") from exc

    if not text:
        raise LLMServiceError("Ollama returned an empty response.")
    return text, settings.ollama_model


# Google Gemini REST -kutsu. Tärkeä tietoturvaratkaisu: API-avain välitetään HTTP-otsikossa
# (x-goog-api-key) eikä URL-kyselyparametrina (?key=...), jottei avain tallennu proxy- tai virhelokeihin.
def _call_gemini(user_prompt: str, settings: Settings) -> tuple[str, str]:
    if not settings.llm_api_key.strip():
        raise LLMServiceError("LLM_API_KEY must be set when LLM_PROVIDER=gemini.")

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.llm_model}:generateContent"
    )
    headers = {"x-goog-api-key": settings.llm_api_key.strip()}
    payload = {
        "system_instruction": {"parts": [{"text": GROUNDING_SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": 0.1},
    }
    try:
        with httpx.Client(timeout=settings.llm_timeout_seconds) as client:
            response = client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
        parts = data["candidates"][0]["content"]["parts"]
        text = "".join(part.get("text", "") for part in parts).strip()
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise LLMServiceError("Gemini language model request failed.") from exc

    if not text:
        raise LLMServiceError("Gemini returned an empty response.")
    return text, settings.llm_model


# OpenAI-yhteensopiva /chat/completions-rajapinta (tukee myös Azure/OpenRouter-yhteensopivia osoitteita).
# Poikkeuskäsittely käärii kaikki HTTP- ja JSON-virheet uuteen LLMServiceErroriin ilman alkuperäistä otsikkodataa.
def _call_openai_compatible(user_prompt: str, settings: Settings) -> tuple[str, str]:
    if not settings.llm_api_key.strip():
        raise LLMServiceError("LLM_API_KEY must be set when LLM_PROVIDER=openai.")

    url = f"{settings.openai_base_url.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {settings.llm_api_key.strip()}"}
    payload = {
        "model": settings.llm_model,
        "messages": [
            {"role": "system", "content": GROUNDING_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.1,
    }
    try:
        with httpx.Client(timeout=settings.llm_timeout_seconds) as client:
            response = client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
        text = data["choices"][0]["message"]["content"].strip()
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise LLMServiceError("OpenAI-compatible language model request failed.") from exc

    if not text:
        raise LLMServiceError("Language model returned an empty response.")
    return text, settings.llm_model


# Pääfunktio valitsee aktiivisen LLM_PROVIDER-asetuksen ajon aikana ilman koodimuutoksia.
# Palauttaa 4-alkioisen tuplen, jossa used_fallback on True vain offline extractive -tilassa.
def generate_rag_answer(
    question: str,
    evidence_blocks: list[dict[str, Any]],
    settings: Settings | None = None,
) -> tuple[str, str, str, bool]:
    """Generate a grounded answer from evidence blocks using the configured provider.

    Returns (answer_text, provider_name, model_name, used_fallback).
    """
    active_settings = settings or get_settings()
    provider = active_settings.llm_provider.strip().lower()

    if provider == "extractive":
        return _build_extractive_answer(evidence_blocks), "extractive", "deterministic", True

    user_prompt = _format_evidence_prompt(question, evidence_blocks)

    if provider == "ollama":
        answer, model = _call_ollama(user_prompt, active_settings)
        return answer, "ollama", model, False
    if provider == "gemini":
        answer, model = _call_gemini(user_prompt, active_settings)
        return answer, "gemini", model, False
    if provider in {"openai", "cloud"}:
        answer, model = _call_openai_compatible(user_prompt, active_settings)
        return answer, provider, model, False

    raise LLMServiceError(f"Unsupported LLM_PROVIDER configured: {provider}")
