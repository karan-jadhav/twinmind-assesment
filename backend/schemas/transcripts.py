from typing import Any

from pydantic import BaseModel, Field, field_validator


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
