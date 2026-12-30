from pathlib import Path

import pytest
from pydantic import ValidationError

from rag_assistant.config import Settings


def test_missing_docs_dir_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DOCS_DIR", raising=False)
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)  # type: ignore[call-arg]
    assert "docs_dir" in str(exc_info.value).lower()


def test_overlap_must_be_smaller_than_max_chars(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="CHUNK_OVERLAP"):
        Settings(
            _env_file=None,
            docs_dir=tmp_path,
            chunk_max_chars=500,
            chunk_overlap=500,
        )


def test_openrouter_requires_api_key(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        docs_dir=tmp_path,
        embed_provider="openrouter",
        llm_provider="openrouter",
        openrouter_api_key=None,
    )
    with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
        settings.validate_for_api()


def test_secret_str_never_exposed_in_repr(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        docs_dir=tmp_path,
        openrouter_api_key="sk-or-super-secret-value-12345",  # type: ignore[arg-type]
    )
    assert "sk-or-super-secret-value-12345" not in repr(settings)
    assert "**********" in repr(settings)
