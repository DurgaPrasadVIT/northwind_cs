"""Hybrid retriever: BM25 (lexical) + dense embeddings (semantic).

Policy text is keyword-heavy (doc IDs, section numbers, "Tier 1", dollar caps) where BM25
excels, but reviewer questions are paraphrased where dense embeddings excel. We fuse the two
with Reciprocal Rank Fusion. The index (chunks + embeddings) is persisted to disk so startup
after the first build is just a load.
"""
from __future__ import annotations

import json
import pickle
from dataclasses import dataclass

import numpy as np

from .config import settings
from .ingest import build_chunks

_INDEX_FILE = settings.index_dir / "policy_index.pkl"


@dataclass
class Hit:
    doc_id: str
    title: str
    section: str
    text: str
    score: float

    def cite(self) -> str:
        return f"{self.doc_id} §{self.section}" if self.section else self.doc_id


def _tokenize(s: str) -> list[str]:
    import re

    return re.findall(r"[a-z0-9]+", s.lower())


class Retriever:
    def __init__(self, chunks: list[dict], embeddings: np.ndarray):
        from rank_bm25 import BM25Okapi

        self.chunks = chunks
        self.embeddings = embeddings
        self._bm25 = BM25Okapi([_tokenize(c["text"]) for c in chunks])

    def _embed_query(self, q: str) -> np.ndarray:
        vec = list(_get_embedder().embed([q]))[0]
        v = np.asarray(vec, dtype=np.float32)
        return v / (np.linalg.norm(v) + 1e-9)

    def search(self, query: str, top_k: int | None = None) -> list[Hit]:
        top_k = top_k or settings.retrieval_top_k
        # Lexical
        bm25_scores = self._bm25.get_scores(_tokenize(query))
        bm25_rank = np.argsort(bm25_scores)[::-1]
        # Semantic
        qv = self._embed_query(query)
        dense_scores = self.embeddings @ qv
        dense_rank = np.argsort(dense_scores)[::-1]
        # Reciprocal Rank Fusion
        k = 60
        fused: dict[int, float] = {}
        for rank, idx in enumerate(bm25_rank):
            fused[idx] = fused.get(idx, 0.0) + 1.0 / (k + rank)
        for rank, idx in enumerate(dense_rank):
            fused[idx] = fused.get(idx, 0.0) + 1.0 / (k + rank)
        order = sorted(fused, key=lambda i: fused[i], reverse=True)[:top_k]
        # Normalize dense cosine to [0,1] for a calibratable relevance score (used by Q&A refusal).
        out = []
        for i in order:
            out.append(
                Hit(
                    doc_id=self.chunks[i]["doc_id"],
                    title=self.chunks[i]["title"],
                    section=self.chunks[i]["section"],
                    text=self.chunks[i]["text"],
                    score=float(dense_scores[i]),
                )
            )
        return out


_embedder = None
_retriever: Retriever | None = None


def _get_embedder():
    global _embedder
    if _embedder is None:
        from fastembed import TextEmbedding

        _embedder = TextEmbedding(model_name=settings.embed_model)
    return _embedder


def _build_and_persist() -> Retriever:
    chunks = [
        {"doc_id": c.doc_id, "title": c.title, "section": c.section, "text": c.text}
        for c in build_chunks()
    ]
    texts = [f"{c['title']} {c['doc_id']} {c['text']}" for c in chunks]
    vecs = list(_get_embedder().embed(texts))
    emb = np.asarray(vecs, dtype=np.float32)
    emb /= np.linalg.norm(emb, axis=1, keepdims=True) + 1e-9
    with open(_INDEX_FILE, "wb") as f:
        pickle.dump({"chunks": chunks, "embeddings": emb}, f)
    return Retriever(chunks, emb)


def get_retriever(rebuild: bool = False) -> Retriever:
    global _retriever
    if _retriever is not None and not rebuild:
        return _retriever
    if _INDEX_FILE.exists() and not rebuild:
        with open(_INDEX_FILE, "rb") as f:
            data = pickle.load(f)
        _retriever = Retriever(data["chunks"], data["embeddings"])
    else:
        _retriever = _build_and_persist()
    return _retriever
