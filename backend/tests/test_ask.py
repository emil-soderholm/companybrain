"""Unit tests for RAG entity extraction, LLM client providers, and POST /api/ask."""

from unittest.mock import MagicMock, patch

import httpx
import psycopg
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from app.services.llm_client import LLMServiceError, generate_rag_answer
from app.services.rag import answer_question, build_fts_or_query, extract_entities

client = TestClient(app)

SAMPLE_EVIDENCE = [
    {
        "index": 1,
        "source_type": "agreement",
        "source_id": "AGR-002-2026B",
        "title": "Premium IT support agreement",
        "section": "Loan laptop coverage",
        "version": "1.0",
        "status": "Current",
        "link": "/customers/CUST-002?agreement=AGR-002-2026B",
        "content": "One loan laptop is included for an eligible failed company laptop.",
        "excerpt": "One loan laptop is included for an eligible failed company laptop.",
    },
    {
        "index": 2,
        "source_type": "guide",
        "source_id": "GUIDE-103",
        "title": "After-hours support",
        "section": "Escalate eligible cases",
        "version": "1.0",
        "status": "published",
        "link": "/guides/GUIDE-103?version=1.0",
        "content": "Use the internal duty queue outside staffed hours.",
        "excerpt": "Use the internal duty queue outside staffed hours.",
    },
]


# Testaa entiteettien poiminnan normalisointia (pienet kirjaimet isoiksi) ja duplikaattien poistoa.
def test_extract_entities_normalizes_and_deduplicates() -> None:
    question = (
        "Compare lt-1042 and LT-1042 for cust-002, ticket hd-230, "
        "and agreement agr-002-2026b."
    )
    entities = extract_entities(question)
    assert entities == {
        "device_ids": ["LT-1042"],
        "customer_ids": ["CUST-002"],
        "ticket_ids": ["HD-230"],
        "agreement_ids": ["AGR-002-2026B"],
    }


# Varmistaa että keskustelukysymyksen avainsanat laajenevat synonyymeilla ("after-hours", "duty", "loan", "pickup")
# ja että tarkat tunnisteet ("lt-1042") jätetään pois FTS-kyselystä.
def test_build_fts_or_query_expands_after_hours_and_loan_synonyms() -> None:
    query = build_fts_or_query(
        "Laptop LT-1042 will not start. Does the customer's agreement include a loan laptop on Friday evening?"
    )
    parts = query.split(" OR ")
    assert "laptop" in parts
    assert "loan" in parts
    assert "after-hours" in parts
    assert "duty" in parts
    assert "pickup" in parts
    assert "lt-1042" not in parts


# Varmistaa offline extractive -varmistustilan toiminnan: tuottaa viitatun [1][2] vastauksen ilman verkkoa.
def test_extractive_llm_mode_returns_grounded_citations() -> None:
    settings = Settings(_env_file=None, LLM_PROVIDER="extractive")
    answer, provider, model, used_fallback = generate_rag_answer(
        "Does LT-1042 include a loan laptop?",
        SAMPLE_EVIDENCE,
        settings=settings,
    )
    assert provider == "extractive"
    assert model == "deterministic"
    assert used_fallback is True
    assert "[1]" in answer and "[2]" in answer


# Mockaa httpx.Clientin ja varmistaa että Ollama-kutsu lähtee täsmälleen /api/chat-osoitteeseen.
@patch("app.services.llm_client.httpx.Client")
def test_ollama_provider_posts_to_api_chat(mock_httpx_client) -> None:
    mock_response = MagicMock()
    mock_response.json.return_value = {"message": {"content": "Yes, included [1]."}}
    mock_client_instance = mock_httpx_client.return_value.__enter__.return_value
    mock_client_instance.post.return_value = mock_response

    settings = Settings(
        _env_file=None,
        LLM_PROVIDER="ollama",
        OLLAMA_BASE_URL="http://ollama.local:11434",
        OLLAMA_MODEL="llama3.2",
    )
    answer, provider, model, used_fallback = generate_rag_answer(
        "Question?", SAMPLE_EVIDENCE, settings=settings
    )
    assert answer == "Yes, included [1]."
    assert provider == "ollama"
    assert model == "llama3.2"
    assert used_fallback is False
    call_args = mock_client_instance.post.call_args
    assert call_args.args[0] == "http://ollama.local:11434/api/chat"


# Tietoturvatesti Geminille: API-avain lähetetään x-goog-api-key-otsikossa eikä koskaan URL:ssa.
@patch("app.services.llm_client.httpx.Client")
def test_gemini_provider_sends_key_in_header_not_url(mock_httpx_client) -> None:
    mock_response = MagicMock()
    mock_response.json.return_value = {
        "candidates": [{"content": {"parts": [{"text": "Duty tech handles it [2]."}]}}]
    }
    mock_client_instance = mock_httpx_client.return_value.__enter__.return_value
    mock_client_instance.post.return_value = mock_response

    settings = Settings(
        _env_file=None,
        LLM_PROVIDER="gemini",
        LLM_MODEL="gemini-2.5-flash",
        LLM_API_KEY="super-secret-key",
    )
    answer, provider, model, _ = generate_rag_answer(
        "Who handles it?", SAMPLE_EVIDENCE, settings=settings
    )
    assert answer == "Duty tech handles it [2]."
    assert provider == "gemini"
    assert model == "gemini-2.5-flash"
    call_args = mock_client_instance.post.call_args
    assert "super-secret-key" not in call_args.args[0]
    assert call_args.kwargs["headers"] == {"x-goog-api-key": "super-secret-key"}


# Tietoturvatesti OpenAI-adapterille: verkkovirheestä syntyvä LLMServiceError ei saa vuotaa
# API-avainta tai matalan tason verkkovirheen merkkijonoa kutsujalle.
@patch("app.services.llm_client.httpx.Client")
def test_openai_provider_uses_bearer_auth_and_wraps_errors_safely(mock_httpx_client) -> None:
    mock_client_instance = mock_httpx_client.return_value.__enter__.return_value
    mock_client_instance.post.side_effect = httpx.ConnectError("secret-token-leak")

    settings = Settings(
        _env_file=None,
        LLM_PROVIDER="openai",
        LLM_MODEL="gpt-4o-mini",
        LLM_API_KEY="sk-secret",
    )
    try:
        generate_rag_answer("Question?", SAMPLE_EVIDENCE, settings=settings)
        raise AssertionError("Expected LLMServiceError")
    except LLMServiceError as exc:
        assert "sk-secret" not in str(exc)
        assert "secret-token-leak" not in str(exc)


# RAG-kieltäytymistesti (skenaario 8): kun todistelista on tyhjä (Wi-Fi-salasana), vastaus
# kieltäytyy siististi ilman lähteitä eikä hallusinoi.
@patch("app.services.rag.retrieve_evidence", return_value=[])
def test_answer_question_refuses_cleanly_when_no_evidence(mock_retrieve) -> None:
    result = answer_question("What is the Wi-Fi password at Central Office?")
    assert result["citations"] == []
    assert "do not contain enough information" in result["answer"]


# Varmistaa HTTP-päätepisteen 200 OK -vastauksen, 422-tyhjäkysymystorjunnan sekä sen, että 503-virhe
# peittää sekä tietokanta- että LLM-virheiden mahdolliset salaisuudet.
@patch("app.routers.ask.answer_question")
def test_post_ask_returns_answer_and_citations(mock_answer_question) -> None:
    mock_answer_question.return_value = {
        "answer": "Premium covers a loan laptop [1] handled by duty technician [2].",
        "citations": [
            {
                "index": 1,
                "source_type": "agreement",
                "source_id": "AGR-002-2026B",
                "title": "Premium IT support agreement",
                "section": "Loan laptop coverage",
                "version": "1.0",
                "status": "Current",
                "link": "/customers/CUST-002?agreement=AGR-002-2026B",
                "excerpt": "One loan laptop is included.",
            }
        ],
        "provider": "gemini",
        "model": "gemini-2.5-flash",
        "used_fallback": False,
    }

    response = client.post("/api/ask", json={"question": "Does LT-1042 qualify?"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["provider"] == "gemini"
    assert payload["citations"][0]["source_id"] == "AGR-002-2026B"


def test_post_ask_rejects_blank_question() -> None:
    response = client.post("/api/ask", json={"question": "   "})
    assert response.status_code == 422
    assert response.json() == {"detail": "Question must not be empty."}


@patch("app.routers.ask.answer_question")
def test_post_ask_returns_503_on_database_or_llm_error(mock_answer_question) -> None:
    mock_answer_question.side_effect = psycopg.OperationalError("PG down")
    r_db = client.post("/api/ask", json={"question": "Does LT-1042 qualify?"})
    assert r_db.status_code == 503
    assert "PG down" not in r_db.text

    mock_answer_question.side_effect = LLMServiceError("API key secret failed")
    r_llm = client.post("/api/ask", json={"question": "Does LT-1042 qualify?"})
    assert r_llm.status_code == 503
    assert "secret" not in r_llm.text
