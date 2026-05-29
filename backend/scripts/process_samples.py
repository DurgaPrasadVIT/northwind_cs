"""Run the five bundled sample submissions through the full pipeline.

Useful for a populated demo and as a fixture source for the eval harness. Requires
OPENROUTER_API_KEY (makes real LLM calls). Idempotent-ish: creates a fresh submission per run.

    cd backend && python -m scripts.process_samples
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# Allow running as a script from the backend/ directory.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlmodel import Session  # noqa: E402

from app.config import settings  # noqa: E402
from app.db import engine, init_db  # noqa: E402
from app.extract import extract_receipt  # noqa: E402
from app.models import Employee, LineItem, Submission, Verdict  # noqa: E402
from app.review import review_line_item  # noqa: E402
from app.seed import seed_employees  # noqa: E402


def main() -> None:
    init_db()
    seed_employees()
    with Session(engine) as s:
        for folder in sorted(settings.submissions_dir.glob("*/")):
            info_path = folder / "employee_info.json"
            if not info_path.exists():
                continue
            info = json.loads(info_path.read_text(encoding="utf-8"))
            emp = s.get(Employee, info["employee_id"])
            dates = (info.get("trip_dates") or "").split(" to ")
            sub = Submission(
                employee_id=emp.id,
                trip_purpose=info.get("trip_purpose", ""),
                trip_start=dates[0] if dates else None,
                trip_end=dates[1] if len(dates) > 1 else None,
                status="processing",
            )
            s.add(sub)
            s.commit()
            s.refresh(sub)
            print(f"\n=== {folder.name} -> submission {sub.id} ({emp.name}) ===")

            for receipt in sorted((folder / "receipts").glob("*")):
                ext = extract_receipt(receipt)["extraction"]
                item = LineItem(
                    submission_id=sub.id,
                    source_filename=receipt.name,
                    extraction_json=json.dumps(ext),
                    category=ext.get("category", "other"),
                    merchant=ext.get("merchant", ""),
                    amount=ext.get("total"),
                    currency=ext.get("currency", "USD"),
                    item_date=ext.get("date"),
                )
                s.add(item)
                s.commit()
                s.refresh(item)
                v = review_line_item(item, sub, emp)
                s.add(
                    Verdict(
                        line_item_id=item.id,
                        status=v["status"],
                        reasoning=v["reasoning"],
                        confidence=v["confidence"],
                        citations_json=json.dumps(v["citations"]),
                        model=v["model"],
                    )
                )
                s.commit()
                cites = ", ".join(c["doc_id"] + " §" + c.get("section", "") for c in v["citations"])
                print(f"  {receipt.name:32} {item.category:16} {v['status']:10} "
                      f"conf={v['confidence']:.2f}  [{cites}]")
            sub.status = "reviewed"
            s.add(sub)
            s.commit()


if __name__ == "__main__":
    main()
