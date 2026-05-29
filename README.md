# Northwind Logistics — AI Expense Pre-Review

An AI-assisted pre-review system for a finance team. A reviewer uploads an employee's trip
receipts (PDF / image / text) and gets, per line item: a category, a verdict
(**compliant / flagged / rejected / needs_info**), the system's reasoning, the **exact
quoted policy clauses** it relied on, and a confidence score. The reviewer can override any
verdict with an audited comment, browse all past submissions, and ask grounded, cited
questions of the policy library. **A human always makes the final call.**

> This README is the single source of truth: how to run it, the architecture, and the
> reasoning behind the design tradeoffs that matter most.

## Project context

Northwind Logistics (fictional) is a mid-size logistics company whose finance team reviews
employee expense submissions by hand against a sprawling policy library. This is an
**AI-assisted pre-review** layer: it ingests a trip's receipts, judges each line item against
the relevant policy clauses, and hands a reviewer a structured, explained, citation-backed
verdict to approve or override. It does not replace the reviewer — it removes the manual
clause-hunting and surfaces what needs attention.

Inputs we work from (provided in this repo):
- **`policies/`** — 8 PDFs that actually contain **24 logical policy documents** (travel &
  expense rules plus deliberate unrelated "noise" like data classification and sustainability).
- **`submissions/`** — 5 sample trips, each an `employee_info.json` (identity, grade, manager,
  trip purpose + dates) and a `receipts/` folder of 4–8 receipts. Each receipt **is** one line
  item; there's no separate claim form.

Reviewer capabilities (all in the browser): start a submission for a seeded or new employee →
upload mixed-format receipts → see per-item category / verdict / reasoning / quoted clauses /
confidence → override with an audited comment → browse history → ask grounded, cited Q&A of the
policy library (which refuses out-of-scope questions).

## Repository structure

```
case_study/
├── policies/                 # provided: policy PDFs (24 logical docs across 8 files)
├── submissions/              # provided: 5 sample trips (employee_info.json + receipts/)
├── backend/                  # FastAPI service
│   ├── app/
│   │   ├── main.py           # app wiring; on startup: seed employees + build/load index
│   │   ├── config.py         # env-driven settings (keys, model IDs, paths)
│   │   ├── ingest.py         # split PDFs → 24 docs → section chunks
│   │   ├── retrieval.py      # hybrid BM25 + dense (bge-small) retriever, persisted
│   │   ├── extract.py        # receipt extraction (text / vision), schema-constrained
│   │   ├── review.py         # per-line-item adjudication + citation-faithfulness guard
│   │   ├── qa.py             # grounded Q&A (+ SSE streaming) with refusal gating
│   │   ├── llm.py            # OpenRouter (OpenAI-compatible) client + structured outputs
│   │   ├── models.py         # SQLModel tables (persistence)
│   │   └── routers/          # /employees, /submissions, /qa
│   ├── scripts/process_samples.py   # run the 5 samples through the pipeline (needs API key)
│   └── data/                 # GITIGNORED: SQLite db, uploads, retrieval index (regenerated)
├── frontend/                 # Next.js 16 + React 19 (Bun, Tailwind v4)
│   └── app/                  # submissions list, new submission, review detail, Q&A
├── eval/                     # evaluation harness + expected-outcomes JSON
└── docker-compose.yml        # one-command local run
```

---

## Run it locally

### Prerequisites
- An **OpenRouter API key** (`OPENROUTER_API_KEY`). The system uses OpenRouter's
  OpenAI-compatible API for text + vision; model IDs are configurable (see `.env.example`).
- Either Docker (one command) **or** Python 3.12 + Bun for the manual path.

### Option A — Docker (recommended)
```bash
cp .env.example .env        # put your OPENROUTER_API_KEY in it
docker compose up --build
# Frontend: http://localhost:3000   Backend/docs: http://localhost:8000/docs
```
The backend mounts `policies/` and `submissions/` read-only (seed data) and a named volume at
`/data` for the SQLite DB, uploaded receipts, and the retrieval index — so **state persists
across restarts**.

### Option B — Manual
```bash
# Backend
cd backend
python -m venv .venv && . .venv/Scripts/activate   # Windows; use bin/activate on *nix
pip install -r requirements.txt
echo "OPENROUTER_API_KEY=sk-or-..." > .env
uvicorn app.main:app --reload --port 8000          # builds the policy index on first boot

# Frontend (new terminal)
cd frontend
cp .env.local.example .env.local
bun install
bun run dev                                        # http://localhost:3000
```

### Populate the demo with the five sample submissions
The five sample employees are **seeded automatically** on startup (selectable in the UI). To
also run their receipts through the pipeline for a populated history:
```bash
cd backend && python -m scripts.process_samples
```

## Data lifecycle & persistence

**A fresh clone requires no manual ingestion step.** Everything derived from `policies/` is
regenerated automatically, so we deliberately **do not commit the database or the index**
(`backend/data/` is gitignored). On first startup the backend:

1. **Seeds the 5 employees** from `submissions/*/employee_info.json` (idempotent).
2. **Builds the retrieval index** from `policies/` and persists it to `backend/data/index/`.
   This downloads the `bge-small` embedding model once (~66 MB, cached globally) and takes a
   few seconds; every subsequent boot just loads the persisted index.

| Artifact | Produced by | Committed to git? |
|---|---|---|
| Policy retrieval index | Auto-built on first boot (deterministic) | No — regenerated |
| Seeded employees | Auto-seeded on first boot | No — regenerated |
| Sample submissions + verdicts | `scripts/process_samples.py` (needs API key) | No — needs your key, non-deterministic |
| Reviewer overrides, uploads, audit log | Created at runtime | No — runtime state |

Why not commit the SQLite DB? It's a binary artifact carrying one machine's runtime state and
uploaded files; LLM verdicts are non-deterministic; and a checked-in index pickle would be
coupled to the embedding-model version. Since the index auto-builds and employees auto-seed,
committing it would add fragility with no benefit. **Persistence that matters** — submissions,
verdicts, and overrides surviving a server restart — is handled by the on-disk SQLite DB
(mounted to a named volume in Docker), not by git.

---

## Architecture

```
Browser ── Next.js 16 (review UI) ──REST──▶ FastAPI
                                              │
   on upload:  Extraction ─▶ Review pipeline ─┤── Hybrid retriever (BM25 + dense, on disk)
               (text/vision)  (classify →      │
                              retrieve →        └── OpenRouter (text + vision LLM)
                              adjudicate)
                                              │
                                   SQLite (employees, submissions, line_items,
                                   verdicts, overrides, audit_log) + receipts on disk
```

| Component | Tech | Notes |
|---|---|---|
| Frontend | Next.js 16 / React 19 (Bun) | History, new-submission + upload, color-coded review with citations & confidence, override, policy Q&A. |
| Backend | FastAPI (Python 3.12) | Routers: `/employees`, `/submissions`, `/qa`. Schema-constrained LLM I/O via Pydantic. |
| Retrieval | BM25 + `bge-small` (fastembed, local) fused with RRF | Index persisted to disk; rebuilt only if missing. |
| LLM / vision | OpenRouter (OpenAI-compatible) | `openai/gpt-5.4-nano` for extraction, adjudication, Q&A, and vision. All roles are configurable per `.env`. |
| Persistence | SQLite + filesystem | Single-file DB; survives restarts. Overrides are append-only and audited. |

### Key design decisions
- **Chunk by logical document + top-level section.** The 8 PDFs actually contain **24 logical
  policies** (`Document: <ID>` headers); a meaningful fraction are deliberate noise (data
  classification, sustainability, etc.). We split on those headers and chunk by top-level
  section so every citation resolves to `<doc-id> §<section>` with quotable text.
- **Hybrid retrieval.** Policy text is keyword-heavy (IDs, "Tier 1", dollar caps) where BM25
  wins; reviewer questions are paraphrased where embeddings win. We fuse both with Reciprocal
  Rank Fusion. Embeddings are local (free, no second provider, fine for ~100 pages).
- **Trip context drives verdicts, not just the receipt.** `employee_info` (purpose, dates,
  attendees) is fed into every adjudication — e.g. alcohol is only allowable in sanctioned
  client entertainment, so a *solo* trip makes it non-reimbursable regardless of amount.
- **Honest uncertainty.** Verdicts are schema-constrained. A decisive verdict
  (compliant/rejected) with no quote that actually exists in a retrieved clause is **downgraded
  to `needs_info`** rather than shown as confident. Q&A **refuses** when top retrieval score is
  below threshold or the question is out of scope, instead of fabricating.
- **Citation faithfulness is enforced in code, not just prompted.** Returned citations are
  dropped unless their quote is found in a retrieved clause; the eval harness independently
  re-checks every quote against the cited document's text.

---

## Verdict taxonomy
`compliant` · `flagged` (likely issue / reviewer attention) · `rejected` (clear, quotable
violation) · `needs_info` (ambiguous or weak retrieval — the honest "I don't know"). Flagged
items are visually distinct in the UI (color-coded left border + badge).

---

## Evaluation harness

```bash
python eval/run_eval.py --expected eval/expected_example.json --out results.json
```
Drop in a JSON of expected outcomes (format documented in `eval/expected_example.json`); the
held-out set plugs straight in. Reported metrics, chosen to map 1:1 to the brief's trust
criteria:

| Metric | What it checks |
|---|---|
| `verdict_accuracy` | System status vs. expected, per line item |
| `category_accuracy` | Extraction classification correctness |
| `retrieval_hit_rate` | Did the expected governing policy doc appear in the retrieved set |
| `citation_faithfulness` | Do quoted clauses actually exist in the cited document |
| `qa_refusal_accuracy` | Refusal correctness on in-scope vs. out-of-scope questions |

---

## Cost & scaling
- **Per submission** ≈ (N receipts × 1 extraction call) + (N × 1 adjudication call); retrieval
  is local/free. All roles currently use a single low-cost model (`openai/gpt-5.4-nano`), but
  each role (`MODEL_FAST` / `MODEL_SMART` / `MODEL_VISION`) is independently configurable, so
  extraction can stay cheap while adjudication moves to a stronger tier if accuracy needs it.
  (Exact $/submission is measured with `scripts/process_samples.py` against your key and
  reported here after a run.)
- **To 10k/day:** the per-line-item pipeline is stateless → horizontally scale FastAPI workers
  behind a queue; move SQLite → Postgres, receipts → object storage, and serve the embeddings
  index from a shared read-only volume or a managed vector DB. Batch extraction and cache
  repeated merchant/category lookups.

## What I'd do next
- Receipt rasterization for truly scanned PDFs (currently best-effort via embedded text +
  vision for images).
- Cross-line-item checks (per-submission approval thresholds are cumulative; duplicate-receipt
  detection).
- Confidence calibration against a larger labeled set; per-category retrieval tuning.
- Reviewer auth + role-based audit instead of a single reviewer identity.
