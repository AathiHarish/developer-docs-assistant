"""Pydantic request, response, health, and internal data schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class AskRequest(BaseModel):
    """Input payload for POST /ask."""

    question: str = Field(..., min_length=1, max_length=600)
    version: str | None = Field(default=None, min_length=1, max_length=32)
    top_k: int | None = Field(default=None, ge=1, le=10)

    @field_validator("question")
    @classmethod
    def _validate_question(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 3:
            raise ValueError("question must be between 3 and 500 characters after trimming")
        if len(stripped) > 500:
            raise ValueError("question must be between 3 and 500 characters after trimming")
        return stripped

    @field_validator("version")
    @classmethod
    def _validate_version(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class SourceItem(BaseModel):
    """A retrieved documentation chunk returned with an /ask response."""

    index: int = Field(..., ge=1)
    title: str
    section: str
    url: str
    version: str
    score: float = Field(..., ge=0.0, le=1.0)
    cited: bool


class AskResponse(BaseModel):
    """Output payload for POST /ask."""

    answered: bool
    answer: str
    refusal_reason: str | None = None
    sources: list[SourceItem]
    request_id: str


class ErrorResponse(BaseModel):
    """Standard error payload returned on 429/503/500 responses."""

    detail: str
    request_id: str


class HealthResponse(BaseModel):
    """Output payload for GET /health."""

    status: str
    store_ready: bool
    chunk_count: int
    indexed_files: int
    embed_provider: str
    embed_model: str
    llm_model: str
    index_mismatch: bool
    mismatch_reason: str | None = None
    versions: list[str]
