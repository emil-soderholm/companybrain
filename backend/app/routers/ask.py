"""RAG Ask Company Brain HTTP endpoint (CB-17)."""

import psycopg
from fastapi import APIRouter, HTTPException, status

from app.schemas.ask import AskRequest, AskResponse
from app.services.llm_client import LLMServiceError
from app.services.rag import answer_question

router = APIRouter(
    prefix="/ask",
    tags=["ask"],
)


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
    if not normalized_question:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Question must not be empty.",
        )

    try:
        result = answer_question(normalized_question, as_of=payload.as_of)
    except psycopg.Error as error:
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
