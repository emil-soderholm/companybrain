"""Central configuration for the Company Brain backend."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    """Configuration loaded from environment variables and backend/.env."""

    database_url: str = Field(
        default=(
            "postgresql://companybrain:changeme@"
            "localhost:5432/companybrain"
        ),
        validation_alias="DATABASE_URL",
    )

    sample_data_dir: str = Field(
        default="../data",
        validation_alias="SAMPLE_DATA_DIR",
    )

    cors_origins_raw: str = Field(
        default="http://localhost:5173",
        validation_alias="CORS_ORIGINS",
    )

    llm_provider: str = Field(
        default="ollama",
        validation_alias="LLM_PROVIDER",
    )

    ollama_base_url: str = Field(
        default="http://localhost:11434",
        validation_alias="OLLAMA_BASE_URL",
    )

    ollama_model: str = Field(
        default="llama3.2",
        validation_alias="OLLAMA_MODEL",
    )

    llm_api_key: str = Field(
        default="",
        validation_alias="LLM_API_KEY",
    )

    llm_model: str = Field(
        default="gemini-2.5-flash",
        validation_alias="LLM_MODEL",
    )

    openai_base_url: str = Field(
        default="https://api.openai.com/v1",
        validation_alias="OPENAI_BASE_URL",
    )

    llm_timeout_seconds: float = Field(
        default=45.0,
        validation_alias="LLM_TIMEOUT_SECONDS",
    )

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins(self) -> list[str]:
        """Return CORS origins as a clean list."""
        return [
            origin.strip()
            for origin in self.cors_origins_raw.split(",")
            if origin.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    """Return one cached settings instance."""
    return Settings()