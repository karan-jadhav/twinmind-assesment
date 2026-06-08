from datetime import datetime
from typing import Any
from typing import Literal

from pydantic import BaseModel, Field, field_validator


TranscriptJobStatus = Literal["queued", "processing", "completed", "failed"]


class TranscriptCreateRequest(BaseModel):
    transcript: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = None

    @field_validator("transcript")
    @classmethod
    def validate_transcript(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("transcript must not be empty")
        return value

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency_key(cls, value: str | None) -> str | None:
        if value is None:
            return None

        value = value.strip()
        if not value:
            raise ValueError("idempotency_key must not be empty")
        return value


class TranscriptCreateResponse(BaseModel):
    transcript_id: str
    job_id: str
    status: str


class TranscriptJobStatusResponse(BaseModel):
    job_id: str
    transcript_id: str
    status: TranscriptJobStatus
    attempts: int
    max_attempts: int
    error_message: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    updated_at: datetime
