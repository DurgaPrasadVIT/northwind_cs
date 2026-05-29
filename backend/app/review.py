"""Per-line-item review: retrieve governing clauses, then adjudicate with trip context.

The verdict is a schema-constrained LLM call. We enforce citation faithfulness two ways:
(1) the prompt hands the model only the retrieved clauses and forbids citing anything else;
(2) after the call we drop any citation whose quote isn't found in a retrieved clause and,
if that leaves a confident verdict unsupported, we downgrade it to needs_info.
"""
from __future__ import annotations

import json

from .config import settings
from .llm import structured
from .models import Employee, LineItem, Submission
from .retrieval import get_retriever
from .schemas import ItemVerdict

REVIEW_SYSTEM = """You are a finance policy pre-reviewer for Northwind Logistics. A human \
makes the final call; your job is to surface what a reviewer needs and explain your reasoning.

Decide a status for ONE expense line item:
- compliant: clearly allowed by the quoted policy.
- flagged: likely violates policy or needs reviewer attention; explain why.
- rejected: clearly and quotably prohibited.
- needs_info: ambiguous, or the retrieved policy doesn't settle it. Prefer this over guessing.

Rules:
- Judge using the EMPLOYEE/TRIP CONTEXT, not just the receipt. E.g. alcohol is only allowed in \
sanctioned client entertainment with an external attendee present; a solo or team-only trip makes \
alcohol non-reimbursable regardless of amount.
- Apply dollar caps inclusive of tax and tip where the policy says so.
- You may ONLY cite from the POLICY CLAUSES provided below. Quote the exact sentence(s) that \
support your verdict in each citation. Never cite a clause you were not given.
- Confidence reflects how well the retrieved policy settles the case. Low retrieval relevance \
=> low confidence => prefer flagged or needs_info over a confident wrong answer."""


def _format_clauses(hits) -> str:
    return "\n\n".join(
        f"[{h.cite()}] ({h.title})\n{h.text[:1200]}" for h in hits
    )


def _retrieval_query(item: LineItem, sub: Submission) -> str:
    ex = json.loads(item.extraction_json or "{}")
    parts = [
        item.category,
        item.merchant,
        f"amount {item.amount} {item.currency}",
        ex.get("attendees_note", ""),
        f"trip purpose: {sub.trip_purpose}",
    ]
    return " ".join(p for p in parts if p)


def review_line_item(item: LineItem, sub: Submission, emp: Employee | None) -> dict:
    retriever = get_retriever()
    hits = retriever.search(_retrieval_query(item, sub))
    allowed_quotes = "\n".join(h.text for h in hits)

    ex = json.loads(item.extraction_json or "{}")
    user = f"""EMPLOYEE/TRIP CONTEXT:
name: {emp.name if emp else '?'} | grade: {emp.grade if emp else '?'} | dept: {emp.department if emp else '?'}
trip purpose: {sub.trip_purpose}
trip dates: {sub.trip_start} to {sub.trip_end}

LINE ITEM:
category: {item.category}
merchant: {item.merchant}
date: {item.item_date}
amount: {item.amount} {item.currency}
extracted: {json.dumps(ex)}

POLICY CLAUSES (cite only these):
{_format_clauses(hits)}
"""

    verdict = structured(settings.model_smart, REVIEW_SYSTEM, user, ItemVerdict)

    # Citation faithfulness guard: keep only citations whose quote appears in a retrieved clause.
    faithful = [
        c for c in verdict.citations
        if c.quote.strip() and c.quote.strip()[:60].lower() in allowed_quotes.lower()
    ]
    status = verdict.status
    confidence = verdict.confidence
    if status in ("compliant", "rejected") and not faithful:
        # A decisive verdict with no supportable citation is untrustworthy -> ask a human.
        status = "needs_info"
        confidence = min(confidence, 0.4)

    return {
        "status": status,
        "reasoning": verdict.reasoning,
        "confidence": confidence,
        "citations": [c.model_dump() for c in faithful],
        "model": settings.model_smart,
    }
