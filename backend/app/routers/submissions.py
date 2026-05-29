from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlmodel import Session, select

from ..config import settings
from ..db import get_session
from ..models import AuditLog, Employee, LineItem, Override, Submission, Verdict
from ..schemas import OverrideCreate, SubmissionCreate

router = APIRouter(prefix="/submissions", tags=["submissions"])


def _audit(session: Session, entity: str, entity_id, action: str, payload: dict, actor="system"):
    session.add(
        AuditLog(
            entity=entity, entity_id=str(entity_id), action=action,
            payload_json=json.dumps(payload), actor=actor,
        )
    )


@router.post("", status_code=201)
def create_submission(body: SubmissionCreate, session: Session = Depends(get_session)) -> dict:
    # Plain dict: a `table=True` SQLModel used as a response_model serializes to `{}`.
    if not session.get(Employee, body.employee_id):
        raise HTTPException(404, "Unknown employee")
    sub = Submission(**body.model_dump())
    session.add(sub)
    session.commit()
    session.refresh(sub)
    _audit(session, "submission", sub.id, "created", body.model_dump())
    session.commit()
    return {
        "id": sub.id,
        "employee_id": sub.employee_id,
        "trip_purpose": sub.trip_purpose,
        "trip_start": sub.trip_start,
        "trip_end": sub.trip_end,
        "status": sub.status,
        "created_at": sub.created_at.isoformat(),
    }


@router.get("")
def list_submissions(
    employee_id: str | None = None,
    status: str | None = None,
    session: Session = Depends(get_session),
) -> list[dict]:
    q = select(Submission)
    if employee_id:
        q = q.where(Submission.employee_id == employee_id)
    if status:
        q = q.where(Submission.status == status)
    q = q.order_by(Submission.created_at.desc())
    out = []
    for sub in session.exec(q).all():
        emp = session.get(Employee, sub.employee_id)
        n_items = len(session.exec(select(LineItem).where(LineItem.submission_id == sub.id)).all())
        out.append(
            {
                "id": sub.id,
                "employee_id": sub.employee_id,
                "employee_name": emp.name if emp else "",
                "trip_purpose": sub.trip_purpose,
                "trip_start": sub.trip_start,
                "trip_end": sub.trip_end,
                "status": sub.status,
                "created_at": sub.created_at.isoformat(),
                "line_item_count": n_items,
            }
        )
    return out


@router.post("/{submission_id}/receipts", status_code=201)
async def upload_receipts(
    submission_id: int,
    files: list[UploadFile] = File(...),
    session: Session = Depends(get_session),
) -> dict:
    """Upload one or more receipts, extract + review each as a line item."""
    sub = session.get(Submission, submission_id)
    if not sub:
        raise HTTPException(404, "Unknown submission")
    emp = session.get(Employee, sub.employee_id)

    from ..extract import extract_receipt
    from ..review import review_line_item

    dest_dir = settings.uploads_dir / str(submission_id)
    dest_dir.mkdir(parents=True, exist_ok=True)

    created_ids = []
    for f in files:
        raw = await f.read()
        path = dest_dir / f.filename
        path.write_bytes(raw)

        extraction = extract_receipt(path)
        item = LineItem(
            submission_id=submission_id,
            source_filename=f.filename,
            raw_text=extraction.get("_raw_text", ""),
            extraction_json=json.dumps(extraction["extraction"]),
            category=extraction["extraction"].get("category", "other"),
            merchant=extraction["extraction"].get("merchant", ""),
            amount=extraction["extraction"].get("total"),
            currency=extraction["extraction"].get("currency", "USD"),
            item_date=extraction["extraction"].get("date"),
        )
        session.add(item)
        session.commit()
        session.refresh(item)

        verdict = review_line_item(item, sub, emp)
        v = Verdict(
            line_item_id=item.id,
            status=verdict["status"],
            reasoning=verdict["reasoning"],
            confidence=verdict["confidence"],
            citations_json=json.dumps(verdict["citations"]),
            model=verdict.get("model", ""),
        )
        session.add(v)
        _audit(session, "line_item", item.id, "reviewed", {"status": verdict["status"]})
        session.commit()
        created_ids.append(item.id)

    sub.status = "reviewed"
    session.add(sub)
    session.commit()
    return {"submission_id": submission_id, "line_item_ids": created_ids}


@router.get("/{submission_id}")
def get_submission(submission_id: int, session: Session = Depends(get_session)) -> dict:
    sub = session.get(Submission, submission_id)
    if not sub:
        raise HTTPException(404, "Unknown submission")
    emp = session.get(Employee, sub.employee_id)
    items = session.exec(select(LineItem).where(LineItem.submission_id == submission_id)).all()

    line_items = []
    for it in items:
        latest_verdict = session.exec(
            select(Verdict).where(Verdict.line_item_id == it.id).order_by(Verdict.created_at.desc())
        ).first()
        overrides = session.exec(
            select(Override).where(Override.line_item_id == it.id).order_by(Override.created_at)
        ).all()
        effective_status = overrides[-1].new_status if overrides else (
            latest_verdict.status if latest_verdict else "needs_info"
        )
        line_items.append(
            {
                "id": it.id,
                "source_filename": it.source_filename,
                "category": it.category,
                "merchant": it.merchant,
                "amount": it.amount,
                "currency": it.currency,
                "item_date": it.item_date,
                "extraction": json.loads(it.extraction_json),
                "verdict": (
                    {
                        "status": latest_verdict.status,
                        "reasoning": latest_verdict.reasoning,
                        "confidence": latest_verdict.confidence,
                        "citations": json.loads(latest_verdict.citations_json),
                        "model": latest_verdict.model,
                    }
                    if latest_verdict
                    else None
                ),
                "overrides": [
                    {
                        "reviewer": o.reviewer,
                        "new_status": o.new_status,
                        "comment": o.comment,
                        "created_at": o.created_at.isoformat(),
                    }
                    for o in overrides
                ],
                "effective_status": effective_status,
            }
        )

    return {
        "id": sub.id,
        "employee": emp.model_dump() if emp else None,
        "trip_purpose": sub.trip_purpose,
        "trip_start": sub.trip_start,
        "trip_end": sub.trip_end,
        "status": sub.status,
        "created_at": sub.created_at.isoformat(),
        "line_items": line_items,
    }


@router.post("/line-items/{line_item_id}/override", status_code=201)
def override_verdict(
    line_item_id: int, body: OverrideCreate, session: Session = Depends(get_session)
) -> dict:
    item = session.get(LineItem, line_item_id)
    if not item:
        raise HTTPException(404, "Unknown line item")
    ov = Override(
        line_item_id=line_item_id,
        reviewer=body.reviewer,
        new_status=body.new_status,
        comment=body.comment,
    )
    session.add(ov)
    _audit(
        session, "line_item", line_item_id, "override",
        {"new_status": body.new_status, "comment": body.comment}, actor=body.reviewer,
    )
    session.commit()
    session.refresh(ov)
    return {
        "line_item_id": line_item_id,
        "new_status": ov.new_status,
        "comment": ov.comment,
        "reviewer": ov.reviewer,
        "created_at": ov.created_at.isoformat(),
    }
