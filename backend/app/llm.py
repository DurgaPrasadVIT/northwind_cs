"""OpenRouter client wrapper (OpenAI-compatible) with schema-constrained helpers."""
from __future__ import annotations

import json
from typing import Iterator, Type, TypeVar

from openai import OpenAI
from pydantic import BaseModel

from .config import settings

T = TypeVar("T", bound=BaseModel)

# Per-request output ceiling (reasoning + answer tokens). Bounds cost and avoids the model
# defaulting its completion budget to the full context window.
MAX_OUTPUT_TOKENS = 16000

_client: OpenAI | None = None


def client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(
            api_key=settings.openrouter_api_key,
            base_url=settings.openrouter_base_url,
        )
    return _client


def _schema_for(model: Type[BaseModel]) -> dict:
    schema = model.model_json_schema()
    schema["additionalProperties"] = False
    return {
        "type": "json_schema",
        "json_schema": {"name": model.__name__, "strict": True, "schema": schema},
    }


def structured(
    model_id: str,
    system: str,
    user_content,  # str or list of content parts (for vision)
    out_model: Type[T],
) -> T:
    """Call the LLM and parse the response into `out_model`.

    Uses json_schema response_format when the model/provider supports it; otherwise
    relies on a strong instruction + json parse. Either way we return a validated model.
    """
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user_content},
    ]

    def _call(response_format) -> str:
        # max_tokens caps output at the request layer. Temperature is omitted because the
        # gpt-5 reasoning models only accept the default.
        resp = client().chat.completions.create(
            model=model_id,
            messages=messages,
            response_format=response_format,
            max_tokens=MAX_OUTPUT_TOKENS,
        )
        if not resp.choices:
            err = getattr(resp, "error", None) or resp.model_dump().get("error")
            raise RuntimeError(f"LLM returned no choices: {err}")
        return resp.choices[0].message.content or "{}"

    try:
        content = _call(_schema_for(out_model))
    except Exception:
        # Fallback for providers that reject json_schema: ask for raw JSON.
        messages[0]["content"] += (
            "\n\nRespond with a single JSON object matching this schema:\n"
            + json.dumps(out_model.model_json_schema())
        )
        content = _call({"type": "json_object"})
    return out_model.model_validate_json(content)


def stream_text(model_id: str, system: str, user_content: str) -> Iterator[str]:
    """Stream a plain-text completion, yielding content deltas as they arrive.

    Used by the SSE Q&A endpoint so the reviewer sees the answer type out token by
    token. Grounding/refusal is enforced by the caller via the system prompt and the
    clauses passed in `user_content`.
    """
    stream = client().chat.completions.create(
        model=model_id,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user_content},
        ],
        max_tokens=MAX_OUTPUT_TOKENS,
        stream=True,
    )
    for chunk in stream:
        if not chunk.choices:
            continue
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta
