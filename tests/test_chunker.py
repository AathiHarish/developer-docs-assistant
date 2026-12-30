from pathlib import Path

import pytest

from rag_assistant.chunker import (
    chunk_markdown_document,
    parse_markdown_file,
    slugify_heading,
)


def test_slugify_heading() -> None:
    assert slugify_heading("Path parameters") == "path-parameters"
    assert slugify_heading("`HTTPException` & Errors!") == "httpexception-errors"


def test_fence_aware_splitting_ignores_headings_in_code(tmp_path: Path) -> None:
    md = tmp_path / "routing.md"
    md.write_text(
        """---
title: Routing
version: "2.1"
---

# Routing

## Path parameters

Use braces in route paths.

```python
## Not a heading!
### Also not a heading!
@app.get("/users/{user_id}")
async def get_user(user_id: int) -> dict[str, int]:
    return {"user_id": user_id}
```

End of section.
""",
        encoding="utf-8",
    )
    parsed = parse_markdown_file(md, tmp_path, "https://docs.example.com", "2.1")
    chunks = chunk_markdown_document(parsed, max_chars=1200, overlap=150, min_chars=20)
    assert len(chunks) == 1
    assert chunks[0].metadata["section_path"] == "Routing > Path parameters"
    assert chunks[0].metadata["url"] == "https://docs.example.com/routing#path-parameters"
    assert "## Not a heading!" in chunks[0].page_content


def test_short_sections_merge_forward_and_last_merges_backward(tmp_path: Path) -> None:
    md = tmp_path / "guide.md"
    md.write_text(
        """# Guide

## Intro

Short.

## Main Section

This is a substantial body section containing enough descriptive content to exceed
the minimum threshold easily.

## Tiny End

End.
""",
        encoding="utf-8",
    )
    parsed = parse_markdown_file(md, tmp_path, "https://docs.example.com", "1.0")
    chunks = chunk_markdown_document(parsed, max_chars=1200, overlap=100, min_chars=80)
    assert len(chunks) == 1
    assert "Short." in chunks[0].page_content
    assert "End." in chunks[0].page_content


def test_long_section_splits_with_overlap(tmp_path: Path) -> None:
    md = tmp_path / "long.md"
    paragraphs = "\n\n".join(
        f"Paragraph {i}: " + ("Detailed framework documentation text. " * 6) for i in range(6)
    )
    md.write_text(f"# Long\n\n## Details\n\n{paragraphs}\n", encoding="utf-8")
    parsed = parse_markdown_file(md, tmp_path, "https://docs.example.com", "2.1")
    chunks = chunk_markdown_document(parsed, max_chars=450, overlap=80, min_chars=20)
    assert len(chunks) >= 3
    for chunk in chunks:
        assert len(chunk.page_content) <= 450
    # Verify sequential chunk IDs and distinct hashes.
    ids = [c.metadata["chunk_id"] for c in chunks]
    assert len(ids) == len(set(ids))
    assert ids[0].split(":")[1] == "0"
    assert ids[1].split(":")[1] == "1"


def test_chunker_rejects_invalid_overlap(tmp_path: Path) -> None:
    md = tmp_path / "a.md"
    md.write_text("# A\n\n## B\n\nHello world content.\n", encoding="utf-8")
    parsed = parse_markdown_file(md, tmp_path, "https://docs.example.com", "1.0")
    with pytest.raises(ValueError, match="overlap"):
        chunk_markdown_document(parsed, max_chars=200, overlap=200, min_chars=20)
