"""Schemas for the retrieval-augmented chatbot (Phase 6)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

RAG_DISCLAIMER = (
    "Retrieval-augmented educational information, not verified medical advice. "
    "Answers are limited to the selected report or medicine reference and cannot "
    "diagnose, prescribe or recommend a dose. Always confirm with a qualified "
    "healthcare professional."
)


class RagChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class RagChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    language: str = Field(default="en", max_length=20)
    report_id: Optional[int] = Field(default=None, ge=1)
    medicine_id: Optional[int] = Field(default=None, ge=1)
    history: list[RagChatTurn] = Field(default_factory=list, max_length=10)

    @field_validator("message")
    @classmethod
    def _message_must_have_content(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty.")
        return cleaned

    @field_validator("language")
    @classmethod
    def _normalise_language(cls, value: str) -> str:
        return value.strip().lower()

    @model_validator(mode="after")
    def _needs_a_source(self) -> "RagChatRequest":
        if self.report_id is None and self.medicine_id is None:
            raise ValueError("Select a report or a medicine before asking a question.")
        return self


class RagSource(BaseModel):
    ref: str
    kind: str  # report | medicine
    title: str
    snippet: str
    page: Optional[int] = None
    score: float = 0.0
    report_id: Optional[int] = None
    medicine_id: Optional[int] = None
    url: str = ""


class RagChatResponse(BaseModel):
    language: str
    answer: str
    provider: str
    model: str
    sources: list[RagSource] = Field(default_factory=list)
    used_report_id: Optional[int] = None
    used_medicine_id: Optional[int] = None
    disclaimer: str = RAG_DISCLAIMER


class RagIndexResponse(BaseModel):
    id: int
    kind: str  # report | medicine
    collection: str
    chunks: int
    skipped: bool
    message: str
