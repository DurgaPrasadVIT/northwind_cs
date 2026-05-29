"""Evaluation harness for the Northwind expense pre-review system.

Drop in a JSON of expected outcomes (see expected_example.json) and get back the metrics
that map to the brief's trust criteria:

  - verdict_accuracy     : did the system reach the expected status per line item
  - category_accuracy    : did extraction classify the category correctly
  - retrieval_hit_rate   : did the expected governing policy doc appear in the retrieved set
  - citation_faithfulness: do the system's quoted clauses actually exist in the cited policy doc
  - qa_refusal           : refusal correctness on in-scope vs out-of-scope questions

Runs the real pipeline (requires OPENROUTER_API_KEY). Usage:

    python eval/run_eval.py --expected eval/expected_example.json [--out results.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import settings  # noqa: E402
from app.extract import extract_receipt  # noqa: E402
from app.ingest import build_chunks  # noqa: E402
from app.models import Employee, LineItem, Submission  # noqa: E402
from app.qa import answer_question  # noqa: E402
from app.retrieval import get_retriever  # noqa: E402
from app.review import _retrieval_query, review_line_item  # noqa: E402


def _employee(info: dict) -> Employee:
    return Employee(
        id=info["employee_id"], name=info.get("name", ""), grade=int(info.get("grade", 0) or 0),
        title=info.get("title", ""), department=info.get("department", ""),
        manager_id=info.get("manager_id", ""), home_base=info.get("home_base", ""),
    )


def _submission(info: dict) -> Submission:
    dates = (info.get("trip_dates") or "").split(" to ")
    return Submission(
        id=0, employee_id=info["employee_id"], trip_purpose=info.get("trip_purpose", ""),
        trip_start=dates[0] if dates else None, trip_end=dates[1] if len(dates) > 1 else None,
    )


def _doc_text_index() -> dict[str, str]:
    """doc_id -> full concatenated policy text, for citation-faithfulness checks."""
    idx: dict[str, str] = {}
    for c in build_chunks():
        idx[c.doc_id] = idx.get(c.doc_id, "") + "\n" + c.text
    return {k: v.lower() for k, v in idx.items()}


def evaluate(expected: dict) -> dict:
    retriever = get_retriever()
    doc_text = _doc_text_index()

    line_results = []
    for folder_name, receipts in expected.get("submissions", {}).items():
        folder = settings.submissions_dir / folder_name
        info = json.loads((folder / "employee_info.json").read_text(encoding="utf-8"))
        emp, sub = _employee(info), _submission(info)

        for fname, exp in receipts.items():
            rpath = folder / "receipts" / fname
            if not rpath.exists():
                continue
            ex = extract_receipt(rpath)["extraction"]
            item = LineItem(
                id=0, submission_id=0, source_filename=fname,
                extraction_json=json.dumps(ex), category=ex.get("category", "other"),
                merchant=ex.get("merchant", ""), amount=ex.get("total"),
                currency=ex.get("currency", "USD"), item_date=ex.get("date"),
            )
            verdict = review_line_item(item, sub, emp)

            # Retrieval hit: expected governing doc(s) present in retrieved set.
            retrieved_docs = {h.doc_id for h in retriever.search(_retrieval_query(item, sub))}
            exp_docs = set(exp.get("expected_doc_ids", []))
            hit = (not exp_docs) or bool(exp_docs & retrieved_docs)

            # Citation faithfulness: each cited quote must exist in that doc's policy text.
            faithful = all(
                c["quote"].strip()[:60].lower() in doc_text.get(c["doc_id"], "")
                for c in verdict["citations"]
            ) if verdict["citations"] else None

            line_results.append({
                "submission": folder_name, "receipt": fname,
                "expected_status": exp.get("expected_status"), "got_status": verdict["status"],
                "status_ok": verdict["status"] == exp.get("expected_status"),
                "expected_category": exp.get("expected_category"), "got_category": item.category,
                "category_ok": item.category == exp.get("expected_category"),
                "retrieval_hit": hit, "citation_faithful": faithful,
                "confidence": verdict["confidence"],
            })

    qa_results = []
    for q in expected.get("qa", []):
        ans = answer_question(q["question"])
        retrieved = {h.doc_id for h in retriever.search(q["question"])}
        exp_docs = set(q.get("expected_doc_ids", []))
        qa_results.append({
            "question": q["question"], "expect_refusal": q.get("expect_refusal", False),
            "refused": ans.refused, "refusal_ok": ans.refused == q.get("expect_refusal", False),
            "retrieval_hit": (not exp_docs) or bool(exp_docs & retrieved),
        })

    def rate(items, key):
        vals = [i[key] for i in items if i[key] is not None]
        return round(sum(vals) / len(vals), 3) if vals else None

    summary = {
        "n_line_items": len(line_results),
        "verdict_accuracy": rate(line_results, "status_ok"),
        "category_accuracy": rate(line_results, "category_ok"),
        "retrieval_hit_rate": rate(line_results, "retrieval_hit"),
        "citation_faithfulness": rate(line_results, "citation_faithful"),
        "n_qa": len(qa_results),
        "qa_refusal_accuracy": rate(qa_results, "refusal_ok"),
    }
    return {"summary": summary, "line_items": line_results, "qa": qa_results}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--expected", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    expected = json.loads(Path(args.expected).read_text(encoding="utf-8"))
    results = evaluate(expected)

    print("\n=== Northwind eval ===")
    for k, v in results["summary"].items():
        print(f"  {k:24} {v}")
    print()
    for r in results["line_items"]:
        mark = "OK " if r["status_ok"] else "XX "
        print(f"  {mark}{r['submission']}/{r['receipt']:30} "
              f"exp={r['expected_status']:10} got={r['got_status']:10} "
              f"hit={r['retrieval_hit']} faithful={r['citation_faithful']}")
    for r in results["qa"]:
        mark = "OK " if r["refusal_ok"] else "XX "
        print(f"  {mark}QA refuse={r['refused']} (expected {r['expect_refusal']}): {r['question'][:50]}")

    if args.out:
        Path(args.out).write_text(json.dumps(results, indent=2), encoding="utf-8")
        print(f"\nWrote {args.out}")


if __name__ == "__main__":
    main()
