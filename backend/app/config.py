"""Application settings, loaded from environment / .env."""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Repo root is two levels up from this file: backend/app/config.py -> repo/
REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- OpenRouter (OpenAI-compatible) ---
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    # Single model for all roles (extraction, adjudication, Q&A, vision) via OpenRouter.
    model_fast: str = "openai/gpt-5.4-nano"
    model_smart: str = "openai/gpt-5.4-nano"
    model_vision: str = "openai/gpt-5.4-nano"

    # --- Data locations ---
    # The case-study data ships at the repo root; allow override for deployment.
    policies_dir: Path = REPO_ROOT / "policies"
    submissions_dir: Path = REPO_ROOT / "submissions"
    data_dir: Path = REPO_ROOT / "backend" / "data"  # writable: db, uploads, index

    # --- Retrieval ---
    embed_model: str = "BAAI/bge-small-en-v1.5"
    retrieval_top_k: int = 6
    qa_min_score: float = 0.30  # below this, Q&A refuses (out-of-scope / weak retrieval)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "northwind.db"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def index_dir(self) -> Path:
        return self.data_dir / "index"


settings = Settings()

for _p in (settings.data_dir, settings.uploads_dir, settings.index_dir):
    _p.mkdir(parents=True, exist_ok=True)
