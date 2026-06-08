from collections.abc import Sequence
import json

import pytest
from pydantic import BaseModel
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.db.base import Base
from backend.db.models import MemoryFile, ProcessingJob, Transcript
from backend.llm.base import ChatMessage
from backend.repositories.memory_files import MemoryFileRepository
from backend.repositories.processing_jobs import ProcessingJobRepository
from backend.repositories.transcripts import TranscriptRepository
from backend.schemas.memories import MemoryExtractionResponse, MemoryPlanResponse
from backend.services.memory_generation import MemoryGenerationService
from backend.services.object_storage import StoredObject


def initial_markdown(path: str, title: str, summary: str) -> str:
    return (
        "---\n"
        f"path: {path}\n"
        "prompt_name: memory-extractor\n"
        "---\n\n"
        "# Work Style\n\n"
        f"## {title}\n\n"
        f"{summary}\n"
    )


@pytest.fixture
def session_factory():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


class FakeLLMService:
    def __init__(self) -> None:
        self.plan_inputs: list[dict[str, object]] = []

    async def complete_structured(
        self,
        *,
        messages: Sequence[ChatMessage],
        schema: type[BaseModel],
        temperature: float | None = None,
        max_completion_tokens: int | None = None,
    ) -> BaseModel:
        assert messages[0]["role"] == "system"
        assert temperature == 0

        if schema is MemoryPlanResponse:
            assert max_completion_tokens == 4096
            plan_input = json.loads(messages[1]["content"])
            self.plan_inputs.append(plan_input)
            memory = plan_input["new_memories"][0]["memory"]
            existing_memory_files = plan_input["existing_memory_files"]
            if existing_memory_files:
                path = existing_memory_files[0]["path"]
                markdown = (
                    f"{existing_memory_files[0]['content_text'].strip()}\n\n"
                    "## Updated remote backend preference\n\n"
                    "The user prefers remote backend roles with async collaboration.\n"
                )
                action = "update"
            else:
                path = memory["suggested_path"]
                markdown = memory["initial_markdown"]
                action = "create"

            return MemoryPlanResponse.model_validate(
                {
                    "operations": [
                        {
                            "action": action,
                            "path": path,
                            "markdown": markdown,
                            "reason": "Planned memory file operation.",
                            "change_summary": [
                                "Planned remote backend preference operation."
                            ],
                            "source_memory_indexes": [0],
                        }
                    ]
                }
            )

        assert max_completion_tokens == 4096
        prompt_input = json.loads(messages[1]["content"])
        assert prompt_input["transcript_id"] == "tr_test"
        assert prompt_input["transcript"] == "User: I prefer remote backend roles."
        return MemoryExtractionResponse.model_validate(
            {
                "memories": [
                    {
                        "type": "preference",
                        "title": "Remote backend preference",
                        "summary": "The user prefers remote backend roles.",
                        "evidence": "User said they prefer remote backend roles.",
                        "confidence": 0.9,
                        "stability": "stable",
                        "suggested_path": "/preferences/work-style.md",
                        "initial_markdown": initial_markdown(
                            "/preferences/work-style.md",
                            "Remote backend preference",
                            "The user prefers remote backend roles.",
                        ),
                        "tags": ["remote", "backend"],
                        "merge_intent": "update",
                    }
                ]
            }
        )


class FakeObjectStorage:
    def __init__(self) -> None:
        self.uploads: list[dict[str, object]] = []
        self.deleted_keys: list[str] = []

    async def upload_bytes(
        self,
        *,
        key: str,
        body: bytes,
        content_type: str | None = None,
        metadata: dict[str, str] | None = None,
    ) -> StoredObject:
        self.uploads.append(
            {
                "key": key,
                "body": body,
                "content_type": content_type,
                "metadata": metadata,
            }
        )
        return StoredObject(
            bucket="twinmind-memory",
            key=key,
            uri=f"s3://twinmind-memory/{key}",
            etag="etag-1",
        )

    async def delete_object(self, *, key: str) -> None:
        self.deleted_keys.append(key)


@pytest.mark.anyio
async def test_memory_generation_processes_job_and_writes_memory_file(
    session_factory,
):
    with session_factory() as session:
        transcript = Transcript(
            id="tr_test",
            content="User: I prefer remote backend roles.",
            metadata_json={},
            idempotency_key="key",
            content_hash="hash",
        )
        job = ProcessingJob(
            id="job_test",
            transcript_id=transcript.id,
            status="queued",
        )
        session.add_all([transcript, job])
        session.commit()

        object_storage = FakeObjectStorage()
        llm_service = FakeLLMService()
        service = MemoryGenerationService(
            transcript_repository=TranscriptRepository(session),
            job_repository=ProcessingJobRepository(session),
            memory_file_repository=MemoryFileRepository(session),
            object_storage=object_storage,
            llm_service=llm_service,
            prompt_text="Extract memories.",
            merger_prompt_text="Merge memories.",
        )

        result = await service.process_job("job_test")

        stored_job = session.get(ProcessingJob, "job_test")
        memory_file = session.scalar(select(MemoryFile))

    assert result.job_id == "job_test"
    assert result.status == "completed"
    assert result.memory_file_count == 1
    assert stored_job is not None
    assert stored_job.status == "completed"
    assert stored_job.attempts == 1
    assert memory_file is not None
    assert memory_file.path == "/preferences/work-style.md"
    assert memory_file.object_key == "memories/preferences/work-style.md"
    assert memory_file.etag == "etag-1"
    assert memory_file.source_transcript_ids == ["tr_test"]
    assert "Remote backend preference" in memory_file.content_text
    assert llm_service.plan_inputs == []
    assert object_storage.uploads == [
        {
            "key": "memories/preferences/work-style.md",
            "body": memory_file.content_text.encode("utf-8"),
            "content_type": "text/markdown; charset=utf-8",
            "metadata": {"transcript_id": "tr_test"},
        }
    ]


@pytest.mark.anyio
async def test_memory_generation_can_delete_obsolete_narrow_memory_file(
    session_factory,
):
    class FruitLLMService(FakeLLMService):
        async def complete_structured(
            self,
            *,
            messages: Sequence[ChatMessage],
            schema: type[BaseModel],
            temperature: float | None = None,
            max_completion_tokens: int | None = None,
        ) -> BaseModel:
            if schema is MemoryExtractionResponse:
                return MemoryExtractionResponse.model_validate(
                    {
                        "memories": [
                            {
                                "type": "preference",
                                "title": "Fruit preference",
                                "summary": "The user likes mango.",
                                "evidence": "User said they like mango.",
                                "confidence": 0.9,
                                "stability": "stable",
                                "suggested_path": "/preferences/food/fruit.md",
                                "initial_markdown": (
                                    "---\n"
                                    "path: /preferences/food/fruit.md\n"
                                    "prompt_name: memory-extractor\n"
                                    "---\n\n"
                                    "# Fruit\n\n"
                                    "## Fruit preference\n\n"
                                    "The user likes mango.\n"
                                ),
                                "tags": ["food", "fruit", "mango"],
                                "merge_intent": "append",
                            }
                        ]
                    }
                )

            plan_input = json.loads(messages[1]["content"])
            self.plan_inputs.append(plan_input)
            return MemoryPlanResponse.model_validate(
                {
                    "operations": [
                        {
                            "action": "create",
                            "path": "/preferences/food/fruit.md",
                            "markdown": (
                                "---\n"
                                "path: /preferences/food/fruit.md\n"
                                "source_transcript_ids:\n"
                                "  - tr_old\n"
                                "  - tr_test\n"
                                "---\n\n"
                                "# Fruit\n\n"
                                "- The user likes bananas.\n"
                                "- The user likes mango.\n"
                            ),
                            "reason": "Fruit preferences belong in one topic file.",
                            "change_summary": ["Created canonical fruit file."],
                            "source_memory_indexes": [0],
                        },
                        {
                            "action": "delete",
                            "path": "/preferences/food/banana.md",
                            "markdown": "",
                            "reason": "Consolidated banana into fruit.md.",
                            "change_summary": ["Deleted narrow banana file."],
                            "source_memory_indexes": [0],
                        },
                    ]
                }
            )

    with session_factory() as session:
        transcript = Transcript(
            id="tr_test",
            content="User: I like mango.",
            metadata_json={},
            idempotency_key="key",
            content_hash="hash",
        )
        job = ProcessingJob(
            id="job_test",
            transcript_id=transcript.id,
            status="queued",
        )
        banana_content = "# Banana\n\nThe user likes bananas.\n"
        banana = MemoryFile(
            id="mf_banana",
            path="/preferences/food/banana.md",
            object_key="memories/preferences/food/banana.md",
            etag="old-etag",
            size_bytes=len(banana_content.encode("utf-8")),
            schema_version=1,
            content_text=banana_content,
            line_count=len(banana_content.splitlines()),
            source_transcript_ids=["tr_old"],
        )
        session.add_all([transcript, job, banana])
        session.commit()

        object_storage = FakeObjectStorage()
        llm_service = FruitLLMService()
        service = MemoryGenerationService(
            transcript_repository=TranscriptRepository(session),
            job_repository=ProcessingJobRepository(session),
            memory_file_repository=MemoryFileRepository(session),
            object_storage=object_storage,
            llm_service=llm_service,
            prompt_text="Extract memories.",
            merger_prompt_text="Plan memories.",
        )

        result = await service.process_job("job_test")

        fruit = session.scalar(
            select(MemoryFile).where(MemoryFile.path == "/preferences/food/fruit.md")
        )
        banana_after = session.scalar(
            select(MemoryFile).where(MemoryFile.path == "/preferences/food/banana.md")
        )

    assert result.memory_file_count == 2
    assert fruit is not None
    assert "bananas" in fruit.content_text
    assert "mango" in fruit.content_text
    assert banana_after is None
    assert object_storage.deleted_keys == ["memories/preferences/food/banana.md"]
    assert llm_service.plan_inputs[0]["existing_memory_files"] == [
        {
            "path": "/preferences/food/banana.md",
            "content_text": banana_content,
        }
    ]


@pytest.mark.anyio
async def test_memory_generation_merges_existing_memory_file(session_factory):
    with session_factory() as session:
        transcript = Transcript(
            id="tr_test",
            content="User: I prefer remote backend roles.",
            metadata_json={},
            idempotency_key="key",
            content_hash="hash",
        )
        job = ProcessingJob(
            id="job_test",
            transcript_id=transcript.id,
            status="queued",
        )
        existing_content = """---
memory_file_id: mf_existing
path: /preferences/work-style.md
prompt_name: memory-extractor
source_transcript_ids:
  - tr_old
---

# Work Style

## Remote backend preference

The user prefers remote backend roles.
"""
        memory_file = MemoryFile(
            id="mf_existing",
            path="/preferences/work-style.md",
            object_key="memories/preferences/work-style.md",
            etag="old-etag",
            size_bytes=len(existing_content.encode("utf-8")),
            schema_version=1,
            content_text=existing_content,
            line_count=len(existing_content.splitlines()),
            source_transcript_ids=["tr_old"],
        )
        session.add_all([transcript, job, memory_file])
        session.commit()

        object_storage = FakeObjectStorage()
        llm_service = FakeLLMService()
        service = MemoryGenerationService(
            transcript_repository=TranscriptRepository(session),
            job_repository=ProcessingJobRepository(session),
            memory_file_repository=MemoryFileRepository(session),
            object_storage=object_storage,
            llm_service=llm_service,
            prompt_text="Extract memories.",
            merger_prompt_text="Merge memories.",
        )

        result = await service.process_job("job_test")

        updated_memory_file = session.get(MemoryFile, "mf_existing")

    assert result.memory_file_count == 1
    assert updated_memory_file is not None
    assert updated_memory_file.object_key == "memories/preferences/work-style.md"
    assert updated_memory_file.etag == "etag-1"
    assert updated_memory_file.source_transcript_ids == ["tr_old", "tr_test"]
    assert "Remote backend preference" in updated_memory_file.content_text
    assert "Updated remote backend preference" in updated_memory_file.content_text
    assert llm_service.plan_inputs == [
        {
            "transcript_id": "tr_test",
            "current_timestamp": llm_service.plan_inputs[0]["current_timestamp"],
            "new_memories": [
                {
                    "index": 0,
                    "memory": {
                        "type": "preference",
                        "title": "Remote backend preference",
                        "summary": "The user prefers remote backend roles.",
                        "evidence": "User said they prefer remote backend roles.",
                        "confidence": 0.9,
                        "stability": "stable",
                        "suggested_path": "/preferences/work-style.md",
                        "initial_markdown": initial_markdown(
                            "/preferences/work-style.md",
                            "Remote backend preference",
                            "The user prefers remote backend roles.",
                        ),
                        "tags": ["remote", "backend"],
                        "merge_intent": "update",
                    },
                }
            ],
            "existing_memory_files": [
                {
                    "path": "/preferences/work-style.md",
                    "content_text": existing_content,
                }
            ],
        }
    ]
    assert object_storage.uploads == [
        {
            "key": "memories/preferences/work-style.md",
            "body": updated_memory_file.content_text.encode("utf-8"),
            "content_type": "text/markdown; charset=utf-8",
            "metadata": {"transcript_id": "tr_test"},
        }
    ]


@pytest.mark.anyio
async def test_memory_generation_uses_planner_for_duplicate_new_candidate_paths(
    session_factory,
):
    class DuplicatePathLLMService(FakeLLMService):
        async def complete_structured(
            self,
            *,
            messages: Sequence[ChatMessage],
            schema: type[BaseModel],
            temperature: float | None = None,
            max_completion_tokens: int | None = None,
        ) -> BaseModel:
            if schema is MemoryExtractionResponse:
                return MemoryExtractionResponse.model_validate(
                    {
                        "memories": [
                            {
                                "type": "preference",
                                "title": "Remote backend preference",
                                "summary": "The user prefers remote backend roles.",
                                "evidence": "User said they prefer remote backend roles.",
                                "confidence": 0.9,
                                "stability": "stable",
                                "suggested_path": "/preferences/work-style.md",
                                "initial_markdown": initial_markdown(
                                    "/preferences/work-style.md",
                                    "Remote backend preference",
                                    "The user prefers remote backend roles.",
                                ),
                                "tags": ["remote", "backend"],
                                "merge_intent": "append",
                            },
                            {
                                "type": "preference",
                                "title": "Async collaboration preference",
                                "summary": "The user prefers async collaboration.",
                                "evidence": "User said they prefer async collaboration.",
                                "confidence": 0.9,
                                "stability": "stable",
                                "suggested_path": "/preferences/work-style.md",
                                "initial_markdown": initial_markdown(
                                    "/preferences/work-style.md",
                                    "Async collaboration preference",
                                    "The user prefers async collaboration.",
                                ),
                                "tags": ["async", "collaboration"],
                                "merge_intent": "append",
                            },
                        ]
                    }
                )

            plan_input = json.loads(messages[1]["content"])
            self.plan_inputs.append(plan_input)
            return MemoryPlanResponse.model_validate(
                {
                    "operations": [
                        {
                            "action": "create",
                            "path": "/preferences/work-style.md",
                            "markdown": (
                                "---\n"
                                "path: /preferences/work-style.md\n"
                                "prompt_name: memory-merger\n"
                                "---\n\n"
                                "# Work Style\n\n"
                                "- The user prefers remote backend roles.\n"
                                "- The user prefers async collaboration.\n"
                            ),
                            "reason": "Combined same-path candidates.",
                            "change_summary": ["Created combined work style file."],
                            "source_memory_indexes": [0, 1],
                        }
                    ]
                }
            )

    with session_factory() as session:
        transcript = Transcript(
            id="tr_test",
            content="User: I prefer remote backend roles.",
            metadata_json={},
            idempotency_key="key",
            content_hash="hash",
        )
        job = ProcessingJob(
            id="job_test",
            transcript_id=transcript.id,
            status="queued",
        )
        session.add_all([transcript, job])
        session.commit()

        object_storage = FakeObjectStorage()
        llm_service = DuplicatePathLLMService()
        service = MemoryGenerationService(
            transcript_repository=TranscriptRepository(session),
            job_repository=ProcessingJobRepository(session),
            memory_file_repository=MemoryFileRepository(session),
            object_storage=object_storage,
            llm_service=llm_service,
            prompt_text="Extract memories.",
            merger_prompt_text="Merge memories.",
        )

        result = await service.process_job("job_test")
        memory_file = session.scalar(select(MemoryFile))

    assert result.memory_file_count == 1
    assert memory_file is not None
    assert "remote backend" in memory_file.content_text
    assert "async collaboration" in memory_file.content_text
    assert len(llm_service.plan_inputs) == 1
