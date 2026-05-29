"""FastAPI entrypoint: wires routers, seeds data, builds the policy index on startup."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .db import init_db
from .seed import seed_employees

log = logging.getLogger("northwind")
logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    n = seed_employees()
    log.info("Seeded %d new employees", n)
    # Build/load the policy retrieval index (lazy import to keep startup import light).
    try:
        from .retrieval import get_retriever

        get_retriever()  # builds + persists on first run, loads thereafter
        log.info("Policy index ready")
    except Exception as e:  # don't crash the API if the index build fails
        log.warning("Policy index not ready: %s", e)
    yield


app = FastAPI(title="Northwind Expense Pre-Review", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


# Routers are imported here (after app creation) to keep module wiring simple.
from .routers import employees, qa, submissions  # noqa: E402

app.include_router(employees.router)
app.include_router(submissions.router)
app.include_router(qa.router)
