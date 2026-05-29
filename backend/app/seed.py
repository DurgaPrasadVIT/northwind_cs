"""Seed the 5 sample employees from submissions/*/employee_info.json on startup.

Idempotent: only inserts employees not already present. Does NOT auto-run the sample
submissions through the pipeline (that would require API calls); it just makes the
employees selectable in the UI as the brief requires.
"""
from __future__ import annotations

import json

from sqlmodel import Session, select

from .config import settings
from .db import engine
from .models import Employee


def seed_employees() -> int:
    added = 0
    with Session(engine) as s:
        for info_path in sorted(settings.submissions_dir.glob("*/employee_info.json")):
            try:
                info = json.loads(info_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            emp_id = info.get("employee_id")
            if not emp_id or s.get(Employee, emp_id):
                continue
            s.add(
                Employee(
                    id=emp_id,
                    name=info.get("name", ""),
                    grade=int(info.get("grade", 0) or 0),
                    title=info.get("title", ""),
                    department=info.get("department", ""),
                    manager_id=info.get("manager_id", ""),
                    home_base=info.get("home_base", ""),
                )
            )
            added += 1
        s.commit()
    return added
