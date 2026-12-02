"""Typed settings loaded from environment variables / `.env`."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="APP_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    env: Literal["dev", "test", "prod"] = "dev"
    log_level: str = "INFO"
    api_key: SecretStr | None = None  # when set, clients must send X-API-Key

    # LLM
    llm_provider: Literal["groq", "openai", "ollama"] = "groq"
    llm_model: str = "llama-3.3-70b-versatile"
    llm_temperature: float = Field(default=0.0, ge=0.0, le=1.0)
    llm_timeout_s: float = Field(default=30.0, gt=0)

    # Database
    database_url: str = "postgresql+psycopg://analyst_ro:analyst_ro_pw@localhost:5432/analytics"
    sql_dialect: str = "postgres"
    allowed_tables: Annotated[tuple[str, ...], NoDecode] = (
        "customers",
        "accounts",
        "merchants",
        "transactions",
    )
    max_rows: int = Field(default=500, ge=1, le=10_000)
    statement_timeout_ms: int = Field(default=5000, ge=100)

    # Agent
    max_attempts: int = Field(default=3, ge=1, le=6)
    schema_top_k: int = Field(default=3, ge=1)
    few_shot_k: int = Field(default=3, ge=0)
    few_shot_path: Path = Path("data/few_shot_examples.json")
    response_row_limit: int = Field(default=100, ge=1)

    @field_validator("allowed_tables", mode="before")
    @classmethod
    def _split_csv(cls, v: object) -> object:
        if isinstance(v, str):
            return tuple(t.strip().lower() for t in v.split(",") if t.strip())
        return v


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
