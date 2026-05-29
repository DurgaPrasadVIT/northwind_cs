"""Pydantic schemas: API I/O + schema-constrained LLM outputs.

The LLM-facing schemas (ReceiptExtraction, ItemVerdict, QAAnswer) double as the JSON
schema we hand the model via structured outputs — we never parse free text.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

VerdictStatus = Literal["compliant", "flagged", "rejected", "needs_info"]
Category = Literal[
    "airfare", "lodging", "ground_transport", "meal_breakfast", "meal_lunch",
    "meal_dinner", "alcohol", "conference", "other",
]


# ---------- LLM-constrained outputs ----------
class ExtractedLine(BaseModel):
    description: str
    amount: Optional[float] = None


class ReceiptExtraction(BaseModel):
    merchant: str = ""
    date: Optional[str] = Field(None, description="ISO date YYYY-MM-DD if determinable")
    category: Category = "other"
    currency: str = "USD"
    subtotal: Optional[float] = None
    tax: Optional[float] = None
    tip: Optional[float] = None
    total: Optional[float] = None
    line_items: list[ExtractedLine] = []
    attendees_note: str = Field(
        "", description="Any text about who attended / external guests / solo dining"
    )


class Citation(BaseModel):
    doc_id: str
    section: str = ""
    quote: str


class ItemVerdict(BaseModel):
    status: VerdictStatus
    reasoning: str
    confidence: float = Field(ge=0.0, le=1.0)
    citations: list[Citation] = []


class QAAnswer(BaseModel):
    answer: str
    refused: bool = False
    citations: list[Citation] = []


# ---------- API I/O ----------
class EmployeeIn(BaseModel):
    id: str
    name: str
    grade: int
    title: str = ""
    department: str = ""
    manager_id: str = ""
    home_base: str = ""


class SubmissionCreate(BaseModel):
    employee_id: str
    trip_purpose: str = ""
    trip_start: Optional[str] = None
    trip_end: Optional[str] = None


class OverrideCreate(BaseModel):
    new_status: VerdictStatus
    comment: str
    reviewer: str = "reviewer"


class QARequest(BaseModel):
    question: str
