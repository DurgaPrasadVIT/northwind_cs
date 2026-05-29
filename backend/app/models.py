"""SQLModel ORM tables — the persistent state (SQLite file on disk)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Employee(SQLModel, table=True):
    id: str = Field(primary_key=True)  # employee_id, e.g. NW-04821
    name: str
    grade: int
    title: str = ""
    department: str = ""
    manager_id: str = ""
    home_base: str = ""


class Submission(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    employee_id: str = Field(foreign_key="employee.id", index=True)
    trip_purpose: str = ""
    trip_start: Optional[str] = None
    trip_end: Optional[str] = None
    status: str = Field(default="processing", index=True)  # processing|reviewed
    created_at: datetime = Field(default_factory=_now, index=True)


class LineItem(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    submission_id: int = Field(foreign_key="submission.id", index=True)
    source_filename: str = ""
    raw_text: str = ""
    extraction_json: str = "{}"  # serialized ReceiptExtraction
    category: str = ""
    merchant: str = ""
    amount: Optional[float] = None
    currency: str = "USD"
    item_date: Optional[str] = None


class Verdict(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    line_item_id: int = Field(foreign_key="lineitem.id", index=True)
    status: str = "needs_info"  # compliant|flagged|rejected|needs_info
    reasoning: str = ""
    confidence: float = 0.0
    citations_json: str = "[]"  # [{doc_id, section, quote}]
    model: str = ""
    created_at: datetime = Field(default_factory=_now)


class Override(SQLModel, table=True):
    """Append-only: reviewer overrides are never mutated, only added."""
    id: Optional[int] = Field(default=None, primary_key=True)
    line_item_id: int = Field(foreign_key="lineitem.id", index=True)
    reviewer: str = "reviewer"
    new_status: str = ""
    comment: str = ""
    created_at: datetime = Field(default_factory=_now)


class AuditLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    entity: str = ""
    entity_id: str = ""
    action: str = ""
    payload_json: str = "{}"
    actor: str = "system"
    created_at: datetime = Field(default_factory=_now, index=True)
