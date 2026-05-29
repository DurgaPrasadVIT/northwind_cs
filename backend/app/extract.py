"""Receipt extraction — multi-format (PDF / image / text).

Strategy: get text cheaply when we can (txt direct, PDF via pdfplumber). If a PDF yields
too little text (scanned image-in-PDF) or the file is an image, fall back to the vision model.
Final structuring is always a schema-constrained LLM call so downstream code never parses free
text. Returns {"extraction": <dict>, "_raw_text": <str>}.
"""
from __future__ import annotations

import base64
import mimetypes
from pathlib import Path

from .config import settings
from .llm import structured
from .schemas import ReceiptExtraction

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
MIN_PDF_TEXT = 40  # below this we treat the PDF as scanned and use vision

EXTRACT_SYSTEM = (
    "You extract structured data from a single expense receipt. Return amounts as numbers "
    "without currency symbols. Pick the most specific category. If the receipt mentions who "
    "dined/attended (e.g. 'solo diner', 'no external attendees', guest counts, client names), "
    "copy that verbatim into attendees_note. Do not infer facts that are not present."
)


def _pdf_text(path: Path) -> str:
    import pdfplumber

    try:
        with pdfplumber.open(path) as pdf:
            return "\n".join((p.extract_text() or "") for p in pdf.pages).strip()
    except Exception:
        return ""


def _data_url(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    b64 = base64.b64encode(path.read_bytes()).decode()
    return f"data:{mime};base64,{b64}"


def extract_receipt(path: Path) -> dict:
    ext = path.suffix.lower()
    raw_text = ""
    use_vision = False

    if ext == ".txt":
        raw_text = path.read_text(encoding="utf-8", errors="ignore")
    elif ext == ".pdf":
        raw_text = _pdf_text(path)
        if len(raw_text) < MIN_PDF_TEXT:
            use_vision = True  # little extractable text: likely a scanned/image PDF
    elif ext in IMAGE_EXTS:
        use_vision = True
    else:
        raw_text = path.read_text(encoding="utf-8", errors="ignore")

    if use_vision and ext in IMAGE_EXTS:
        user_content = [
            {"type": "text", "text": "Extract the receipt."},
            {"type": "image_url", "image_url": {"url": _data_url(path)}},
        ]
        extraction = structured(
            settings.model_vision, EXTRACT_SYSTEM, user_content, ReceiptExtraction
        )
    else:
        # Text path: text files and text-bearing PDFs.
        extraction = structured(
            settings.model_fast,
            EXTRACT_SYSTEM,
            f"Receipt text:\n\n{raw_text or '(no extractable text)'}",
            ReceiptExtraction,
        )

    return {"extraction": extraction.model_dump(), "_raw_text": raw_text}
