"""Public HTTP request and response contracts."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: UUID | None = None
    prompt: str = Field(min_length=1, max_length=16000)

    @field_validator("prompt")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("prompt must not be blank")
        return value


class ChatResponse(BaseModel):
    request_id: str
    conversation_id: UUID | None = None
    text: str
