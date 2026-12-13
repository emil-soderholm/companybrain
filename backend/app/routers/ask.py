"""RAG Ask Company Brain HTTP endpoint (CB-17)."""

import psycopg
from fastapi import APIRouter, HTTPException, status

from app.schemas.ask import AskRequest, AskResponse
from app.services.llm_client import LLMServiceError
from app.services.rag import answer_question

# RAG-avustajan HTTP-reititin (/api/ask). POST-metodia käytetään koska kysymykset voivat
# olla pitkiä luonnollisen kielen lauseita ja niihin liittyy JSON-runko (question + valinnainen as_of).
router = APIRouter(
    prefix="/ask",
    tags=["ask"],
)


# Erottelee kolme virhetasoa: 422 jos kysymys on tyhjä, 503 jos tietokanta ei vastaa,
# ja 503 jos ulkoinen/paikallinen kielimallipalvelu (Ollama/Gemini/OpenAI) ei ole tavoitettavissa.
@router.post(
    "",
    response_model=AskResponse,
    summary="Ask Company Brain (RAG)",
    responses={
        422: {"description": "Question validation failed"},
        503: {"description": "PostgreSQL or LLM service is temporarily unavailable"},
    },
)
def post_ask(payload: AskRequest) -> AskResponse:
    """Answer a technician question using grounded Company Brain records."""
    normalized_question = payload.question.strip()
    # Pelkkä välilyöntisyöte pysäytetään 422-statuksella ennen turhia DB- ja LLM-kutsuja.
    if not normalized_question:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Question must not be empty.",
        )

    try:
        result = answer_question(normalized_question, as_of=payload.as_of)
    except psycopg.Error as error:
        # Tietokantavirhe ja LLM-palvelun häiriö palautetaan molemmat hallitusti HTTP 503 -koodilla,
        # jotta frontend osaa näyttää teknikoille siistin "palvelu tilapäisesti pois käytöstä" -tilan.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Knowledge base data is temporarily unavailable.",
        ) from error
    except LLMServiceError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Language model service is temporarily unavailable.",
        ) from error

    return AskResponse.model_validate(result)
