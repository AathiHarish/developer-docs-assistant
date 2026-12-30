from rag_assistant.citations import (
    build_suggestion_sources,
    validate_and_normalize_citations,
)
from rag_assistant.store import RetrievedChunk


def test_valid_and_multi_citations_normalized() -> None:
    result = validate_and_normalize_citations(
        "Use braces [1, 2] and validate types [2][99].",
        max_index=3,
    )
    assert result.answer == "Use braces [1][2] and validate types [2]."
    assert result.cited_indices == [1, 2]
    assert result.invalid_citations_stripped == [99]


def test_only_invalid_citations_returns_empty_cited_list() -> None:
    result = validate_and_normalize_citations("Claim [7] and [8].", max_index=2)
    assert result.cited_indices == []
    assert result.invalid_citations_stripped == [7, 8]
    assert "[7]" not in result.answer


def test_suggestion_sources_deduplicated_by_page() -> None:
    chunks = [
        RetrievedChunk(
            "c1", "t1", "Routing", "Routing > A", "https://ex.dev/routing#a", "2.1", "r.md", 0.3
        ),
        RetrievedChunk(
            "c2", "t2", "Routing", "Routing > B", "https://ex.dev/routing#b", "2.1", "r.md", 0.2
        ),
        RetrievedChunk(
            "c3", "t3", "Auth", "Auth > JWT", "https://ex.dev/auth#jwt", "2.1", "auth.md", 0.15
        ),
    ]
    suggestions = build_suggestion_sources(chunks, limit=3)
    assert len(suggestions) == 2
    assert suggestions[0].url == "https://ex.dev/routing#a"
    assert suggestions[1].url == "https://ex.dev/auth#jwt"
    assert all(not s.cited for s in suggestions)
