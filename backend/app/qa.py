"""Grounded policy Q&A with out-of-scope refusal.

If the best retrieved clause scores below the configured threshold, we refuse rather than
fabricate (the brief tests this deliberately). Otherwise we answer only from retrieved clauses
and cite exact quotes.
"""
from __future__ import annotations

import json
from typing import Iterator

from .config import settings
from .llm import stream_text, structured
from .retrieval import get_retriever
from .schemas import Citation, QAAnswer

QA_SYSTEM = """You answer questions about Northwind Logistics' policy library, using ONLY the \
policy clauses provided. Quote the exact supporting text in each citation and reference its \
document id and section. If the provided clauses do not answer the question, set refused=true \
and say the policy library does not cover it. Never use outside knowledge or invent clauses."""

REFUSAL = QAAnswer(
    answer="I can't answer that from the Northwind policy library — it doesn't appear to be covered.",
    refused=True,
    citations=[],
)


def answer_question(question: str) -> QAAnswer:
    retriever = get_retriever()
    hits = retriever.search(question)
    if not hits or hits[0].score < settings.qa_min_score:
        return REFUSAL

    clauses = "\n\n".join(f"[{h.cite()}] ({h.title})\n{h.text[:1200]}" for h in hits)
    user = f"QUESTION: {question}\n\nPOLICY CLAUSES (use only these):\n{clauses}"
    ans = structured(settings.model_smart, QA_SYSTEM, user, QAAnswer)

    # Drop citations not grounded in retrieved text.
    allowed = "\n".join(h.text for h in hits).lower()
    ans.citations = [c for c in ans.citations if c.quote.strip()[:60].lower() in allowed]
    return ans


STREAM_SYSTEM = (
    QA_SYSTEM
    + " Respond in prose only (no JSON). Do not fabricate citations in the prose; the "
    "supporting clauses are returned separately."
)


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


def answer_question_stream(question: str) -> Iterator[str]:
    """Server-Sent Events stream for grounded Q&A.

    Emits, in order: a `meta` event (refused flag), `delta` events with answer text as
    it generates, a `citations` event with the grounding clauses, then `done`. Mirrors
    the refusal gating of `answer_question` so behavior stays consistent with eval.
    """
    retriever = get_retriever()
    hits = retriever.search(question)

    if not hits or hits[0].score < settings.qa_min_score:
        yield _sse({"type": "meta", "refused": True})
        yield _sse({"type": "delta", "text": REFUSAL.answer})
        yield _sse({"type": "citations", "citations": []})
        yield _sse({"type": "done"})
        return

    yield _sse({"type": "meta", "refused": False})
    clauses = "\n\n".join(f"[{h.cite()}] ({h.title})\n{h.text[:1200]}" for h in hits)
    user = f"QUESTION: {question}\n\nPOLICY CLAUSES (use only these):\n{clauses}"
    try:
        for delta in stream_text(settings.model_smart, STREAM_SYSTEM, user):
            yield _sse({"type": "delta", "text": delta})
    except Exception as e:  # surface a clean error to the client mid-stream
        yield _sse({"type": "error", "message": str(e)})
        return

    # Citations are the retrieved clauses themselves: grounded by construction.
    citations = [
        Citation(doc_id=h.doc_id, section=h.section, quote=h.text[:400]).model_dump()
        for h in hits
    ]
    yield _sse({"type": "citations", "citations": citations})
    yield _sse({"type": "done"})
