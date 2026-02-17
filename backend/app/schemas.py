from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    mode: Literal["practice", "interview"] = "practice"
    chat_history: list[ChatMessage] = Field(default_factory=list)


class ChatResponse(BaseModel):
    reply: str
    mode: Literal["practice", "interview"]
    topic: str
    mastery_score: float
    correctness: float
    retrieved_context: list[str]


class StartSessionRequest(BaseModel):
    mode: Literal["practice", "interview"] = "practice"
    topic: str | None = None


class StartSessionResponse(BaseModel):
    reply: str
    mode: Literal["practice", "interview"]
    topic: str
    retrieved_context: list[str]


class PersistedMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    topic: str | None = None
    created_at: str | None = None


class ResumeStateResponse(BaseModel):
    active_mode: Literal["practice", "interview"]
    practice_messages: list[PersistedMessage]
    interview_messages: list[PersistedMessage]


class ActiveModeRequest(BaseModel):
    mode: Literal["practice", "interview"]


class ActiveModeResponse(BaseModel):
    mode: Literal["practice", "interview"]


class SessionResetRequest(BaseModel):
    mode: Literal["practice", "interview", "all"] = "all"


class SessionResetResponse(BaseModel):
    mode: Literal["practice", "interview", "all"]
    deleted_interactions: int
    active_mode: Literal["practice", "interview"]


class ConversationTurn(BaseModel):
    id: int
    mode: Literal["practice", "interview"]
    topic: str
    user_message: str
    assistant_message: str
    correctness: float
    created_at: str


class MasteryItem(BaseModel):
    topic_id: int
    topic: str
    mastery: float
    updated_at: str


class MasteryResponse(BaseModel):
    items: list[MasteryItem]


class IngestResponse(BaseModel):
    documents_indexed: int
    topics_synced: int
    first_topic: str


class ConversationDumpResponse(BaseModel):
    generated_at: str
    active_mode: Literal["practice", "interview"]
    total_turns: int
    turns: list[ConversationTurn]
    mastery: list[MasteryItem]
