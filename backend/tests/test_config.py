"""Tests for Company Brain backend configuration."""

from app.config import Settings


# Testaa Settings-konfiguraatioluokkaa (_env_file=None eristää testit kehittäjän omasta .env-tiedostosta,
# jotta paikalliset ympäristömuuttujat eivät riko deterministisiä yksikkötestejä).
def test_settings_have_safe_defaults() -> None:
    """Settings should provide safe local development defaults."""
    settings = Settings(_env_file=None)

    assert settings.database_url == (
        "postgresql://companybrain:changeme@"
        "localhost:5432/companybrain"
    )
    assert settings.sample_data_dir == "../data"
    assert settings.cors_origins == ["http://localhost:5173"]
    assert settings.llm_provider == "ollama"
    assert settings.ollama_base_url == "http://localhost:11434"
    assert settings.ollama_model == "llama3.2"
    assert settings.llm_api_key == ""


# Varmistaa että pilkuilla ja välilyönneillä erotettu CORS-merkkijono siistiytyy puhtaaksi listaksi.
def test_cors_origins_are_split_and_cleaned(monkeypatch) -> None:
    """Comma-separated CORS origins should become a clean list."""
    monkeypatch.setenv(
        "CORS_ORIGINS",
        (
            "http://localhost:5173, "
            "http://localhost:4173, ,"
        ),
    )

    settings = Settings(_env_file=None)

    assert settings.cors_origins == [
        "http://localhost:5173",
        "http://localhost:4173",
    ]


# Varmistaa että tuotannon DATABASE_URL- ja LLM-asetukset voidaan ylikirjoittaa ympäristömuuttujilla
# ilman koodimuutoksia (esim. LXC 2:n systemd EnvironmentFile -tiedostossa).
def test_database_url_can_be_overridden(monkeypatch) -> None:
    """DATABASE_URL should override its development default."""
    test_database_url = (
        "postgresql://test-user:test-password@"
        "test-host:5432/test-database"
    )
    monkeypatch.setenv("DATABASE_URL", test_database_url)

    settings = Settings(_env_file=None)

    assert settings.database_url == test_database_url


def test_llm_settings_can_be_overridden(monkeypatch) -> None:
    """LLM environment variables should override their defaults."""
    monkeypatch.setenv("LLM_PROVIDER", "cloud")
    monkeypatch.setenv("OLLAMA_MODEL", "test-model")
    monkeypatch.setenv("LLM_API_KEY", "test-api-key")

    settings = Settings(_env_file=None)

    assert settings.llm_provider == "cloud"
    assert settings.ollama_model == "test-model"
    assert settings.llm_api_key == "test-api-key"