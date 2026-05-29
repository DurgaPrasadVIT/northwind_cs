"""Policy ingestion.

The 8 PDFs in policies/ concatenate ~24 *logical* documents, each beginning with a
`Document: <ID>` header. We split on those headers, then chunk each document by top-level
section number (`1.`, `2.`, ...) so a citation can resolve to `<doc_id> §<section>` with an
exact quotable clause.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict

import pdfplumber

from .config import settings

# Normalize the mojibake pdfplumber emits for § and bullet glyphs.
_REPLACEMENTS = {"�": "", "•": "-"}

DOC_HEADER = re.compile(r"Document:\s*([A-Z]{3}-\d{3})\s+Version", re.I)
# Top-level section heading: line beginning with "N." then a capitalized title word.
# This deliberately ignores subsection markers ("2.1.") and version-table rows ("1.0 2020"),
# keeping each top-level section (with its subsections) as one coherent, citable chunk.
SECTION_RE = re.compile(r"(?m)^(\d{1,2})\.\s+(?=[A-Za-z])")


@dataclass
class Chunk:
    doc_id: str
    title: str
    section: str  # e.g. "2" or "2.3"
    text: str

    def cite(self) -> str:
        return f"{self.doc_id} §{self.section}" if self.section else self.doc_id


def _clean(text: str) -> str:
    for a, b in _REPLACEMENTS.items():
        text = text.replace(a, b)
    return text


def _read_pdf(path) -> str:
    with pdfplumber.open(path) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def _split_documents(full: str) -> list[tuple[str, str, str]]:
    """Return [(doc_id, title, body)]. Title is the line just before the Document: header."""
    matches = list(DOC_HEADER.finditer(full))
    docs = []
    for i, m in enumerate(matches):
        doc_id = m.group(1).upper()
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(full)
        # Title is the non-empty line immediately preceding the header.
        preceding = full[:start].rstrip().splitlines()
        title = preceding[-1].strip() if preceding else doc_id
        docs.append((doc_id, title, full[start:end]))
    return docs


def _chunk_sections(doc_id: str, title: str, body: str) -> list[Chunk]:
    """Chunk a document body by top-level section number."""
    marks = [(m.start(), m.group(1)) for m in SECTION_RE.finditer(body)]
    chunks: list[Chunk] = []
    if not marks:
        chunks.append(Chunk(doc_id, title, "", body.strip()))
        return chunks
    for idx, (pos, section) in enumerate(marks):
        end = marks[idx + 1][0] if idx + 1 < len(marks) else len(body)
        text = body[pos:end].strip()
        if len(text) > 30:  # drop fragments
            chunks.append(Chunk(doc_id, title, section, text))
    return chunks


def build_chunks() -> list[Chunk]:
    chunks: list[Chunk] = []
    for pdf_path in sorted(settings.policies_dir.glob("*.pdf")):
        full = _clean(_read_pdf(pdf_path))
        for doc_id, title, body in _split_documents(full):
            chunks.extend(_chunk_sections(doc_id, title, body))
    return chunks


def chunks_as_dicts() -> list[dict]:
    return [asdict(c) for c in build_chunks()]


if __name__ == "__main__":  # quick manual check: python -m app.ingest
    cs = build_chunks()
    docs = sorted({c.doc_id for c in cs})
    print(f"{len(cs)} chunks across {len(docs)} documents: {', '.join(docs)}")
