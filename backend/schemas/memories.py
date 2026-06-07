from typing import Literal

from pydantic import BaseModel, Field, field_validator


MemoryType = Literal[
    "fact",
    "preference",
    "goal",
    "project",
    "relationship",
    "commitment",
    "event",
    "correction",
    "uncertain",
]
MemoryStability = Literal["stable", "episodic", "temporary", "uncertain"]
MemoryMergeIntent = Literal["create", "append", "update", "supersede", "skip"]


class MemoryCandidate(BaseModel):
    type: MemoryType
    title: str
    summary: str
    evidence: str
    confidence: float = Field(ge=0, le=1)
    stability: MemoryStability
    suggested_path: str
    tags: list[str] = Field(default_factory=list)
    merge_intent: MemoryMergeIntent

    @field_validator("suggested_path")
    @classmethod
    def validate_suggested_path(cls, value: str) -> str:
        if not value.startswith("/"):
            raise ValueError("suggested_path must start with /")
        if not value.endswith(".md"):
            raise ValueError("suggested_path must end with .md")
        if "\\" in value or "://" in value or "~" in value:
            raise ValueError("suggested_path contains unsafe characters")
        parts = value.split("/")
        if any(part in {"..", "."} for part in parts):
            raise ValueError("suggested_path must not contain relative segments")
        if "" in parts[1:]:
            raise ValueError("suggested_path must not contain duplicate slashes")
        return value


class MemoryExtractionResponse(BaseModel):
    memories: list[MemoryCandidate] = Field(default_factory=list)
