"""Citation parsing, validation, and normalization utilities."""

from __future__ import annotations

import re
from dataclasses import dataclass

from rag_assistant.schemas import SourceItem
from rag_assistant.store import RetrievedChunk

# Matches bracketed numeric citation groups like [1], [2], [1, 3], [1,2].
_BRACKET_CITATION_RE = re.compile(r"\[(\s*\d+(?:\s*,\s*\d+)*\s*)\]")
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")
_SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+([.,;:!?])")


@dataclass(frozen=True)
class CitationResult:
    """Normalized answer text and citation diagnostics."""

    answer: str
    cited_indices: list[int]
    invalid_citations_stripped: list[int]


def validate_and_normalize_citations(answer: str, max_index: int) -> CitationResult:
    """Keep only citations matching [1..max_index] and strip invalid markers from text."""
    cited: set[int] = set()
    invalid: list[int] = []

    def _replace(match: re.Match[str]) -> str:
        raw_nums = [int(part.strip()) for part in match.group(1).split(",")]
        valid_nums: list[int] = []
        for num in raw_nums:
            if 1 <= num <= max_index:
                valid_nums.append(num)
                cited.add(num)
            else:
                invalid.append(num)
        if not valid_nums:
            return ""
        return "".join(f"[{num}]" for num in valid_nums)

    cleaned = _BRACKET_CITATION_RE.sub(_replace, answer)
    cleaned = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", cleaned)
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned).strip()

    return CitationResult(
        answer=cleaned,
        cited_indices=sorted(cited),
        invalid_citations_stripped=sorted(set(invalid)),
    )


def build_sources(chunks: list[RetrievedChunk], cited_indices: set[int]) -> list[SourceItem]:
    """Build SourceItem list for all retrieved chunks with cited flags set."""
    return [
        SourceItem(
            index=idx,
            title=chunk.doc_title,
            section=chunk.section_path,
            url=chunk.url,
            version=chunk.version,
            score=chunk.score,
            cited=idx in cited_indices,
        )
        for idx, chunk in enumerate(chunks, start=1)
    ]


def build_suggestion_sources(chunks: list[RetrievedChunk], limit: int = 3) -> list[SourceItem]:
    """Build up to `limit` unique page suggestions deduplicated by base URL."""
    suggestions: list[SourceItem] = []
    seen_pages: set[str] = set()
    for chunk in chunks:
        page_url = chunk.url.split("#", 1)[0]
        if page_url in seen_pages:
            continue
        seen_pages.add(page_url)
        suggestions.append(
            SourceItem(
                index=len(suggestions) + 1,
                title=chunk.doc_title,
                section=chunk.section_path,
                url=chunk.url,
                version=chunk.version,
                score=chunk.score,
                cited=False,
            )
        )
        if len(suggestions) >= limit:
            break
    return suggestions
