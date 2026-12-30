"""Validated runtime configuration powered by pydantic-settings."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

EmbedProvider = Literal["openrouter", "local", "onnx", "stub"]
LlmProvider = Literal["openrouter", "stub"]

DEFAULT_REFUSAL_TEXT = "I could not find an answer to that question in the indexed documentation."


class Settings(BaseSettings):
    """Application settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Documentation source
    docs_dir: Path = Field(..., description="Folder of markdown files to index")
    docs_base_url: str = Field(
        default="https://docs.novaapi.dev",
        description="Base URL used to build citation URLs when front matter has no url",
    )
    doc_version: str = Field(
        default="1.0",
        min_length=1,
        max_length=32,
        description="Fallback version when a file has no front matter version",
    )

    # Chunking parameters
    chunk_max_chars: int = Field(default=1200, ge=200, le=8000)
    chunk_overlap: int = Field(default=150, ge=0, le=2000)
    chunk_min_chars: int = Field(default=100, ge=0, le=1000)

    # Embedding backend
    embed_provider: EmbedProvider = Field(default="openrouter")
    embed_model: str = Field(default="nvidia/nemotron-3.5-embed-8b:free", min_length=1)
    embed_batch_size: int = Field(default=32, ge=1, le=256)

    # LLM backend
    llm_provider: LlmProvider = Field(default="openrouter")
    llm_model: str = Field(default="z-ai/glm-5.3:free", min_length=1)

    # OpenRouter credentials & endpoint
    openrouter_api_key: SecretStr | None = Field(default=None)
    openrouter_base_url: str = Field(default="https://openrouter.ai/api/v1", min_length=1)

    # Retrieval & refusal
    top_k: int = Field(default=5, ge=1, le=10)
    min_score: float = Field(default=0.35, ge=0.0, le=1.0)
    refusal_text: str = Field(default=DEFAULT_REFUSAL_TEXT, min_length=1)

    # Storage & logging
    chroma_dir: Path = Field(default=Path("./chroma"))
    chroma_collection: str = Field(default="developer_docs", min_length=1)
    logs_dir: Path = Field(default=Path("./logs"))
    log_level: str = Field(default="INFO")

    # Resilience & security
    request_timeout_seconds: float = Field(default=30.0, gt=0.0, le=300.0)
    llm_max_retries: int = Field(default=3, ge=0, le=10)
    rate_limit_per_min: int = Field(default=0, ge=0, le=10000)
    cors_origins: str = Field(default="")

    @field_validator("docs_base_url", "openrouter_base_url")
    @classmethod
    def _strip_trailing_slash(cls, value: str) -> str:
        return value.strip().rstrip("/")

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        normalized = value.strip().upper()
        valid = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if normalized not in valid:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(valid)}, got {value!r}")
        return normalized

    @field_validator("openrouter_api_key", mode="before")
    @classmethod
    def _blank_key_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def _validate_cross_field_rules(self) -> Settings:
        if self.chunk_overlap >= self.chunk_max_chars:
            raise ValueError(
                f"CHUNK_OVERLAP ({self.chunk_overlap}) must be less than "
                f"CHUNK_MAX_CHARS ({self.chunk_max_chars})"
            )
        if self.chunk_min_chars >= self.chunk_max_chars:
            raise ValueError(
                f"CHUNK_MIN_CHARS ({self.chunk_min_chars}) must be less than "
                f"CHUNK_MAX_CHARS ({self.chunk_max_chars})"
            )
        return self

    def require_openrouter_key(self) -> str:
        """Return the OpenRouter API key string or raise a clear configuration error."""
        if self.openrouter_api_key is None or not self.openrouter_api_key.get_secret_value():
            raise ValueError(
                "OPENROUTER_API_KEY is required when EMBED_PROVIDER='openrouter' "
                "or LLM_PROVIDER='openrouter'."
            )
        return self.openrouter_api_key.get_secret_value()

    def validate_for_api(self) -> None:
        """Validate all settings required to start the HTTP API."""
        if self.embed_provider == "openrouter" or self.llm_provider == "openrouter":
            self.require_openrouter_key()

    def validate_for_ingest(self) -> None:
        """Validate all settings required to run the ingestion pipeline."""
        if not self.docs_dir.exists() or not self.docs_dir.is_dir():
            raise ValueError(f"DOCS_DIR does not exist or is not a directory: {self.docs_dir}")
        if self.embed_provider == "openrouter":
            self.require_openrouter_key()

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def state_file(self) -> Path:
        return self.chroma_dir / "ingest_state.json"

    @property
    def ask_log_file(self) -> Path:
        return self.logs_dir / "ask.jsonl"

    def config_signature(self, embedding_dim: int) -> dict[str, str | int]:
        """Return the canonical config signature that governs index compatibility."""
        return {
            "chunk_max_chars": self.chunk_max_chars,
            "chunk_overlap": self.chunk_overlap,
            "chunk_min_chars": self.chunk_min_chars,
            "embed_provider": self.embed_provider,
            "embed_model": self.embed_model,
            "embedding_dim": embedding_dim,
        }


def load_settings() -> Settings:
    """Load settings from the environment and optional .env file."""
    return Settings()  # type: ignore[call-arg]
