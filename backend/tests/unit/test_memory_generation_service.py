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
from backend.schemas.memories import MemoryExtractionResponse
from backend.services.memory_generation import MemoryGenerationService
from backend.services.object_storage import StoredObject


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
    async def complete_structured(
        self,
        *,
        messages: Sequence[ChatMessage],
        schema: type[BaseModel],
        temperature: float | None = None,
        max_completion_tokens: int | None = None,
    ) -> BaseModel:
        assert temperature == 0
        assert max_completion_tokens == 2048
        assert messages[0]["role"] == "system"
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
                        "tags": ["remote", "backend"],
                        "merge_intent": "update",
                    }
                ]
            }
        )


class FakeObjectStorage:
    def __init__(self) -> None:
        self.uploads: list[dict[str, object]] = []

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
        service = MemoryGenerationService(
            transcript_repository=TranscriptRepository(session),
            job_repository=ProcessingJobRepository(session),
            memory_file_repository=MemoryFileRepository(session),
            object_storage=object_storage,
            llm_service=FakeLLMService(),
            prompt_text="Extract memories.",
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
    assert object_storage.uploads == [
        {
            "key": "memories/preferences/work-style.md",
            "body": memory_file.content_text.encode("utf-8"),
            "content_type": "text/markdown; charset=utf-8",
            "metadata": {"transcript_id": "tr_test"},
        }
    ]
