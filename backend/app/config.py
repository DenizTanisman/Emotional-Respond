"""Central configuration. All secrets/flags come from the environment (.env).

No secret is ever hardcoded here (§0.5). `VAULT_KEY` is required and the app
fails fast if it is missing or malformed when crypto is actually used.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Project paths (repo-relative, not hardcoded absolutes).
BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
BRAIN_DIR = REPO_ROOT / "brain"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Crypto / vault. 32-byte key as 64 hex chars (AES-256). Validated on use.
    vault_key: str = Field(default="", alias="VAULT_KEY")

    # LLM
    mock_mode: bool = Field(default=True, alias="MOCK_MODE")
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    llm_model: str = Field(default="claude-haiku-4-5-20251001", alias="LLM_MODEL")

    # Web
    frontend_origin: str = Field(default="http://localhost:5173", alias="FRONTEND_ORIGIN")

    # Database file locations (physical red/green separation).
    app_db_path: str = Field(default=str(BACKEND_DIR / "app.db"), alias="APP_DB_PATH")
    vault_db_path: str = Field(default=str(BACKEND_DIR / "vault.db"), alias="VAULT_DB_PATH")

    @property
    def app_db_url(self) -> str:
        return f"sqlite:///{self.app_db_path}"

    @property
    def vault_db_url(self) -> str:
        return f"sqlite:///{self.vault_db_path}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
