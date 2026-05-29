from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from ..schemas import QAAnswer, QARequest

router = APIRouter(prefix="/qa", tags=["qa"])


@router.post("", response_model=QAAnswer)
def ask(body: QARequest) -> QAAnswer:
    # Implemented in the QA pipeline (app.qa); imported lazily so the API boots
    # even before LLM/retrieval deps are configured.
    from ..qa import answer_question

    return answer_question(body.question)


@router.post("/stream")
def ask_stream(body: QARequest) -> StreamingResponse:
    """Server-Sent Events variant: streams the grounded answer token by token,
    then the supporting citations. Same refusal behavior as the non-streaming route."""
    from ..qa import answer_question_stream

    return StreamingResponse(
        answer_question_stream(body.question),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
