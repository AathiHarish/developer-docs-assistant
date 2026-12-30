"""Fence-aware Markdown chunker with front matter parsing and LangChain Documents."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from langchain_core.documents import Document

_FRONT_MATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.DOTALL)
_FENCE_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*#*\s*$")
_SLUG_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s-]")
_SLUG_SPACE_RE = re.compile(r"[\s-]+")


@dataclass(frozen=True)
class RawSection:
    """Intermediate parsed section before merging and splitting."""

    heading_path: str
    anchor: str
    content: str


@dataclass(frozen=True)
class ParsedMarkdown:
    """Parsed metadata and body extracted from a Markdown file."""

    title: str
    version: str
    base_url: str
    body: str
    file_path: str
    file_hash: str


def slugify_heading(heading: str) -> str:
    """Convert a Markdown heading to a GitHub-style URL anchor slug."""
    cleaned = heading.strip().lower()
    cleaned = re.sub(r"`([^`]*)`", r"\1", cleaned)
    cleaned = _SLUG_NON_ALNUM_RE.sub("", cleaned)
    cleaned = _SLUG_SPACE_RE.sub("-", cleaned).strip("-")
    return cleaned


def _humanize_stem(stem: str) -> str:
    return stem.replace("-", " ").replace("_", " ").strip().title() or "Untitled"


def _compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _parse_front_matter(text: str) -> tuple[dict[str, Any], str]:
    match = _FRONT_MATTER_RE.match(text)
    if not match:
        return {}, text
    raw_yaml = match.group(1)
    loaded = yaml.safe_load(raw_yaml)
    metadata = loaded if isinstance(loaded, dict) else {}
    return metadata, text[match.end() :]


def _find_first_h1(body: str) -> str | None:
    in_fence = False
    fence_char = ""
    fence_len = 0
    for line in body.splitlines():
        fence_match = _FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
            continue
        if in_fence:
            continue
        heading_match = _HEADING_RE.match(line)
        if heading_match and len(heading_match.group(1)) == 1:
            return heading_match.group(2).strip()
    return None


def _build_base_url(docs_base_url: str, rel_posix_path: str, override_url: str | None) -> str:
    if override_url and override_url.strip():
        return override_url.strip().split("#", 1)[0].rstrip("/")
    without_ext = rel_posix_path.removesuffix(".md")
    if without_ext.endswith("/index"):
        without_ext = without_ext.removesuffix("/index")
    elif without_ext == "index":
        without_ext = ""
    base = docs_base_url.rstrip("/")
    return f"{base}/{without_ext}" if without_ext else base


def parse_markdown_file(
    file_path: Path,
    docs_dir: Path,
    docs_base_url: str,
    default_version: str,
) -> ParsedMarkdown:
    """Read and parse a Markdown file's front matter, metadata, and raw hash."""
    raw_bytes = file_path.read_bytes()
    file_hash = _compute_sha256(raw_bytes)
    text = raw_bytes.decode("utf-8")
    rel_posix_path = file_path.relative_to(docs_dir).as_posix()

    front_matter, body = _parse_front_matter(text)
    h1 = _find_first_h1(body)

    fm_title = front_matter.get("title")
    if isinstance(fm_title, str) and fm_title.strip():
        title = fm_title.strip()
    elif h1:
        title = h1
    else:
        title = _humanize_stem(file_path.stem)

    fm_version = front_matter.get("version")
    version = (
        str(fm_version).strip()
        if fm_version is not None and str(fm_version).strip()
        else default_version
    )

    fm_url = front_matter.get("url")
    base_url = _build_base_url(
        docs_base_url=docs_base_url,
        rel_posix_path=rel_posix_path,
        override_url=fm_url if isinstance(fm_url, str) else None,
    )

    return ParsedMarkdown(
        title=title,
        version=version,
        base_url=base_url,
        body=body,
        file_path=rel_posix_path,
        file_hash=file_hash,
    )


def _split_into_sections(body: str, doc_title: str) -> list[RawSection]:
    """Split Markdown body by ## and ### headings while respecting code fences."""
    sections: list[RawSection] = []
    current_h2: str | None = None
    current_h3: str | None = None
    current_anchor = ""
    buffer: list[str] = []

    in_fence = False
    fence_char = ""
    fence_len = 0

    def current_path() -> str:
        parts = [doc_title]
        if current_h2:
            parts.append(current_h2)
        if current_h3:
            parts.append(current_h3)
        return " > ".join(parts)

    def flush() -> None:
        text = "\n".join(buffer).strip()
        buffer.clear()
        if text:
            sections.append(
                RawSection(
                    heading_path=current_path(),
                    anchor=current_anchor,
                    content=text,
                )
            )

    for line in body.splitlines():
        fence_match = _FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
            buffer.append(line)
            continue

        if not in_fence:
            heading_match = _HEADING_RE.match(line)
            if heading_match:
                level = len(heading_match.group(1))
                heading_text = heading_match.group(2).strip()
                if level == 1:
                    # Skip duplicate top-level H1 line from body content; title is in metadata.
                    if buffer:
                        flush()
                    continue
                if level == 2:
                    flush()
                    current_h2 = heading_text
                    current_h3 = None
                    current_anchor = slugify_heading(heading_text)
                    buffer.append(f"## {heading_text}")
                    continue
                if level == 3:
                    flush()
                    current_h3 = heading_text
                    current_anchor = slugify_heading(heading_text)
                    buffer.append(f"### {heading_text}")
                    continue

        buffer.append(line)

    flush()
    return sections


def _merge_short_sections(sections: list[RawSection], min_chars: int) -> list[RawSection]:
    """Merge sections shorter than min_chars into the next (or previous if last)."""
    if min_chars <= 0 or len(sections) <= 1:
        return sections

    merged: list[RawSection] = []
    pending: RawSection | None = None

    for section in sections:
        if pending is not None:
            combined_content = f"{pending.content}\n\n{section.content}".strip()
            combined = RawSection(
                heading_path=section.heading_path,
                anchor=section.anchor or pending.anchor,
                content=combined_content,
            )
            pending = None
            if len(combined.content) < min_chars:
                pending = combined
            else:
                merged.append(combined)
        elif len(section.content) < min_chars:
            pending = section
        else:
            merged.append(section)

    if pending is not None:
        if merged:
            prev = merged.pop()
            merged.append(
                RawSection(
                    heading_path=prev.heading_path,
                    anchor=prev.anchor,
                    content=f"{prev.content}\n\n{pending.content}".strip(),
                )
            )
        else:
            merged.append(pending)

    return merged


def _split_oversized_text(text: str, max_chars: int, overlap: int) -> list[str]:
    """Split text exceeding max_chars by paragraph, then line, then hard window with overlap."""
    stripped = text.strip()
    if len(stripped) <= max_chars:
        return [stripped] if stripped else []

    # Break into atomic units preferring paragraphs, then lines, then fixed windows.
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", stripped) if p.strip()]
    units: list[str] = []
    for para in paragraphs:
        if len(para) <= max_chars:
            units.append(para)
        else:
            lines = [ln for ln in para.splitlines() if ln.strip()]
            line_buf = ""
            for ln in lines:
                candidate = f"{line_buf}\n{ln}".strip() if line_buf else ln
                if len(candidate) <= max_chars:
                    line_buf = candidate
                else:
                    if line_buf:
                        units.append(line_buf)
                    if len(ln) <= max_chars:
                        line_buf = ln
                    else:
                        step = max(1, max_chars - overlap)
                        for start in range(0, len(ln), step):
                            piece = ln[start : start + max_chars].strip()
                            if piece:
                                units.append(piece)
                        line_buf = ""
            if line_buf:
                units.append(line_buf)

    chunks: list[str] = []
    current = ""
    for unit in units:
        if not current:
            current = unit
            continue
        candidate = f"{current}\n\n{unit}"
        if len(candidate) <= max_chars:
            current = candidate
        else:
            chunks.append(current)
            if overlap > 0:
                tail = current[-overlap:].lstrip()
                combined = f"{tail}\n\n{unit}".strip()
                # Keep unit intact if adding overlap would exceed max_chars.
                current = combined if len(combined) <= max_chars else unit
            else:
                current = unit

    if current:
        chunks.append(current)

    return chunks


def build_chunk_id(file_path: str, chunk_index: int, text: str) -> str:
    """Create a deterministic chunk primary key combining path, index, and content hash."""
    chunk_hash = _compute_sha256(text.encode("utf-8"))[:12]
    return f"{file_path}:{chunk_index}:{chunk_hash}"


def chunk_markdown_document(
    parsed: ParsedMarkdown,
    max_chars: int = 1200,
    overlap: int = 150,
    min_chars: int = 100,
) -> list[Document]:
    """Chunk a parsed Markdown file into LangChain Documents with rich citation metadata."""
    if overlap >= max_chars:
        raise ValueError(f"overlap ({overlap}) must be less than max_chars ({max_chars})")
    if min_chars >= max_chars:
        raise ValueError(f"min_chars ({min_chars}) must be less than max_chars ({max_chars})")

    sections = _split_into_sections(parsed.body, doc_title=parsed.title)
    merged_sections = _merge_short_sections(sections, min_chars=min_chars)

    documents: list[Document] = []
    chunk_index = 0
    for section in merged_sections:
        pieces = _split_oversized_text(section.content, max_chars=max_chars, overlap=overlap)
        url = f"{parsed.base_url}#{section.anchor}" if section.anchor else parsed.base_url
        for piece in pieces:
            chunk_id = build_chunk_id(parsed.file_path, chunk_index, piece)
            documents.append(
                Document(
                    page_content=piece,
                    metadata={
                        "chunk_id": chunk_id,
                        "doc_title": parsed.title,
                        "section_path": section.heading_path,
                        "url": url,
                        "version": parsed.version,
                        "file_path": parsed.file_path,
                        "file_hash": parsed.file_hash,
                        "chunk_index": chunk_index,
                    },
                )
            )
            chunk_index += 1

    return documents
