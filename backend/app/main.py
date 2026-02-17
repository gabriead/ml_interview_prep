from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

from .chat_service import generate_reply, generate_session_starter
from .database import init_db
from .repository import (
    clear_interactions,
    get_active_mode,
    get_conversation_dump,
    get_or_create_topic,
    format_conversation_dump_markdown,
    log_interaction,
    get_mastery_snapshot,
    get_recent_messages_by_mode,
    set_active_mode,
)
from .schemas import (
    ActiveModeRequest,
    ActiveModeResponse,
    ChatRequest,
    ChatResponse,
    ConversationDumpResponse,
    IngestResponse,
    MasteryResponse,
    ResumeStateResponse,
    SessionResetRequest,
    SessionResetResponse,
    StartSessionRequest,
    StartSessionResponse,
)
from .rag import ingest_curriculum

app = FastAPI(title="ML Interview Tutor API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/ingest", response_model=IngestResponse)
def ingest() -> IngestResponse:
    try:
        result = ingest_curriculum()
        return IngestResponse(**result)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {exc}") from exc


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    try:
        set_active_mode(request.mode)
        result = generate_reply(
            message=request.message,
            mode=request.mode,
            chat_history=[msg.model_dump() for msg in request.chat_history],
        )
        return ChatResponse(**result)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Chat failed: {exc}") from exc


@app.post("/api/session/start", response_model=StartSessionResponse)
def session_start(request: StartSessionRequest) -> StartSessionResponse:
    try:
        set_active_mode(request.mode)
        result = generate_session_starter(mode=request.mode, topic=request.topic)
        topic_id = get_or_create_topic(str(result.get("topic", "General ML")))
        # Persist assistant-only starter so sessions/dumps can resume exactly where onboarding stopped.
        log_interaction(
            topic_id=topic_id,
            mode=request.mode,
            user_message="",
            assistant_message=str(result.get("reply", "")),
            correctness=0.5,
        )
        return StartSessionResponse(**result)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Session start failed: {exc}") from exc


@app.get("/api/session/resume", response_model=ResumeStateResponse)
def session_resume() -> ResumeStateResponse:
    return ResumeStateResponse(
        active_mode=get_active_mode(),
        practice_messages=get_recent_messages_by_mode("practice", limit_pairs=30),
        interview_messages=get_recent_messages_by_mode("interview", limit_pairs=30),
    )


@app.put("/api/session/active-mode", response_model=ActiveModeResponse)
def session_set_active_mode(request: ActiveModeRequest) -> ActiveModeResponse:
    set_active_mode(request.mode)
    return ActiveModeResponse(mode=request.mode)


@app.post("/api/session/reset", response_model=SessionResetResponse)
def session_reset(request: SessionResetRequest) -> SessionResetResponse:
    deleted = clear_interactions(request.mode)
    return SessionResetResponse(
        mode=request.mode,
        deleted_interactions=deleted,
        active_mode=get_active_mode(),
    )


@app.get("/api/session/dump", response_model=ConversationDumpResponse)
def session_dump(format: Literal["json", "markdown"] = "json") -> ConversationDumpResponse | PlainTextResponse:
    dump = get_conversation_dump()
    if format == "markdown":
        markdown = format_conversation_dump_markdown(dump)
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        headers = {
            "Content-Disposition": f'attachment; filename="ml_tutor_conversation_{timestamp}.md"'
        }
        return PlainTextResponse(markdown, media_type="text/markdown; charset=utf-8", headers=headers)
    return ConversationDumpResponse(**dump)


@app.get("/api/mastery", response_model=MasteryResponse)
def mastery() -> MasteryResponse:
    return MasteryResponse(items=get_mastery_snapshot())
