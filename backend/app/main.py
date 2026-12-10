"""FastAPI entry point for Company Brain (LXC 2).

Track B Owner: Neea
"""

from fastapi import FastAPI, Response, status
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import customers, laptops
from app.services.database import check_database_connection

app = FastAPI(
    title="Company Brain API",
    description="Internal support API and RAG service for Ember Island IT Services.",
    version="0.1.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

settings = get_settings()

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(customers.router, prefix="/api")
app.include_router(laptops.router, prefix="/api")

@app.get(
    "/api/health",
    tags=["health"],
    responses={
        200: {
            "description": "API and PostgreSQL are available",
        },
        503: {
            "description": "API is running but PostgreSQL is unavailable",
        },
    },
)
def health_check(response: Response) -> dict[str, str]:
    """Return API and PostgreSQL availability status."""
    if check_database_connection():
        return {
            "status": "ok",
            "service": "companybrain-api",
            "database": "connected",
        }

    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return {
        "status": "degraded",
        "service": "companybrain-api",
        "database": "unavailable",
    }


# TODO(CB-06, CB-11, CB-12, CB-17): Register routers under /api:
#   - app.include_router(customers.router, prefix="/api")
#   - app.include_router(laptops.router, prefix="/api")
#   - app.include_router(tickets.router, prefix="/api")
#   - app.include_router(agreements.router, prefix="/api")
#   - app.include_router(guides.router, prefix="/api")
#   - app.include_router(ask.router, prefix="/api")
