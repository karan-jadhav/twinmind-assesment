from typing import Literal, Self

from pydantic import BaseModel, Field, field_validator, model_validator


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
MemoryOperationAction = Literal["create", "update", "delete", "skip"]


def validate_memory_path(value: str, *, allow_empty: bool = False) -> str:
    if allow_empty and value == "":
        return value
    if not value.startswith("/"):
        raise ValueError("path must start with /")
    if not value.endswith(".md"):
        raise ValueError("path must end with .md")
    if "\\" in value or "://" in value or "~" in value:
        raise ValueError("path contains unsafe characters")
    parts = value.split("/")
    if any(part in {"..", "."} for part in parts):
        raise ValueError("path must not contain relative segments")
    if "" in parts[1:]:
        raise ValueError("path must not contain duplicate slashes")
    return value


class MemoryCandidate(BaseModel):
    type: MemoryType
    title: str
    summary: str
    evidence: str
    confidence: float = Field(ge=0, le=1)
    stability: MemoryStability
    suggested_path: str
    initial_markdown: str
    tags: list[str] = Field(default_factory=list)
    merge_intent: MemoryMergeIntent

    @field_validator("suggested_path")
    @classmethod
    def validate_suggested_path(cls, value: str) -> str:
        return validate_memory_path(value)

    @field_validator("initial_markdown")
    @classmethod
    def validate_initial_markdown(cls, value: str) -> str:
        if value == "":
            return value
        value = value.strip()
        if not value:
            raise ValueError("initial_markdown must not be empty")
        return value + "\n"

    @model_validator(mode="after")
    def validate_candidate_payload(self) -> Self:
        if self.merge_intent == "skip":
            if self.initial_markdown:
                raise ValueError("skip memories must use empty initial_markdown")
            return self

        if not self.initial_markdown:
            raise ValueError("writable memories require initial_markdown")
        if self.suggested_path not in self.initial_markdown:
            raise ValueError("initial_markdown must include suggested_path")
        return self


class MemoryExtractionResponse(BaseModel):
    memories: list[MemoryCandidate] = Field(default_factory=list)


class MemoryFileOperation(BaseModel):
    action: MemoryOperationAction
    path: str
    markdown: str
    reason: str
    change_summary: list[str] = Field(default_factory=list)
    source_memory_indexes: list[int] = Field(default_factory=list)

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: str) -> str:
        return validate_memory_path(value, allow_empty=True)

    @field_validator("markdown")
    @classmethod
    def validate_markdown(cls, value: str) -> str:
        if value == "":
            return value
        value = value.strip()
        if not value:
            raise ValueError("markdown must not be empty")
        return value + "\n"

    @model_validator(mode="after")
    def validate_action_payload(self) -> Self:
        if self.action in {"create", "update"}:
            if not self.path:
                raise ValueError("create/update operations require path")
            if not self.markdown:
                raise ValueError("create/update operations require markdown")
        if self.action == "delete":
            if not self.path:
                raise ValueError("delete operations require path")
            if self.markdown:
                raise ValueError("delete operations must use empty markdown")
        if self.action == "skip":
            if self.path or self.markdown:
                raise ValueError("skip operations must use empty path and markdown")
        return self


class MemoryPlanResponse(BaseModel):
    operations: list[MemoryFileOperation] = Field(default_factory=list)
