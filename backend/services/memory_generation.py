from collections.abc import Sequence
from datetime import UTC, datetime
import json
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from pydantic import BaseModel

from backend.config import ROOT_DIR, Settings, get_settings
from backend.db.models import MemoryFile, ProcessingJob, Transcript
from backend.llm.base import ChatMessage
from backend.llm.openrouter import OpenRouterLLMService
from backend.repositories.memory_files import MemoryFileRepository
from backend.repositories.processing_jobs import ProcessingJobRepository
from backend.repositories.transcripts import TranscriptRepository
from backend.schemas.memories import MemoryCandidate, MemoryExtractionResponse
from backend.services.object_storage import ObjectStorageService, StoredObject


class StructuredLLMService(Protocol):
    async def complete_structured(
        self,
        *,
        messages: Sequence[ChatMessage],
        schema: type[BaseModel],
        temperature: float | None = None,
        max_completion_tokens: int | None = None,
    ) -> BaseModel: ...


class ObjectStorageUploader(Protocol):
    async def upload_bytes(
        self,
        *,
        key: str,
        body: bytes,
        content_type: str | None = None,
        metadata: dict[str, str] | None = None,
    ) -> StoredObject: ...


class MemoryGenerationResult(BaseModel):
    job_id: str
    status: str
    memory_file_count: int


class FakeMemoryLLMService:
    async def complete_structured(
        self,
        *,
        messages: Sequence[ChatMessage],
        schema: type[BaseModel],
        temperature: float | None = None,
        max_completion_tokens: int | None = None,
    ) -> BaseModel:
        prompt_input = json.loads(messages[-1]["content"])
        transcript = prompt_input["transcript"]
        if "prefer" not in transcript.lower() and "project" not in transcript.lower():
            return schema.model_validate({"memories": []})

        return schema.model_validate(
            {
                "memories": [
                    {
                        "type": "preference",
                        "title": "Transcript preference",
                        "summary": "The transcript includes a durable user preference.",
                        "evidence": transcript[:240],
                        "confidence": 0.75,
                        "stability": "stable",
                        "suggested_path": "/preferences/transcript-preferences.md",
                        "tags": ["preference", "transcript"],
                        "merge_intent": "append",
                    }
                ]
            }
        )


class MemoryGenerationService:
    def __init__(
        self,
        *,
        transcript_repository: TranscriptRepository,
        job_repository: ProcessingJobRepository,
        memory_file_repository: MemoryFileRepository,
        object_storage: ObjectStorageUploader,
        llm_service: StructuredLLMService,
        prompt_text: str,
    ) -> None:
        self.transcript_repository = transcript_repository
        self.job_repository = job_repository
        self.memory_file_repository = memory_file_repository
        self.object_storage = object_storage
        self.llm_service = llm_service
        self.prompt_text = prompt_text

    async def process_job(self, job_id: str) -> MemoryGenerationResult:
        job = self._get_job(job_id)
        self._mark_processing(job)

        try:
            transcript = self._get_transcript(job.transcript_id)
            extraction = await self._extract_memories(transcript)
            memory_file_count = await self._write_memory_files(transcript, extraction)
            self._mark_completed(job)
            return MemoryGenerationResult(
                job_id=job.id,
                status=job.status,
                memory_file_count=memory_file_count,
            )
        except Exception as exc:
            self._mark_failed(job, exc)
            raise

    def _get_job(self, job_id: str) -> ProcessingJob:
        job = self.job_repository.get(job_id)
        if job is None:
            raise ValueError(f"Processing job not found: {job_id}")
        return job

    def _get_transcript(self, transcript_id: str) -> Transcript:
        transcript = self.transcript_repository.get(transcript_id)
        if transcript is None:
            raise ValueError(f"Transcript not found: {transcript_id}")
        return transcript

    def _mark_processing(self, job: ProcessingJob) -> None:
        job.status = "processing"
        job.attempts += 1
        job.started_at = datetime.now(UTC)
        job.updated_at = datetime.now(UTC)
        self.job_repository.session.commit()

    def _mark_completed(self, job: ProcessingJob) -> None:
        job.status = "completed"
        job.completed_at = datetime.now(UTC)
        job.updated_at = datetime.now(UTC)
        self.job_repository.session.commit()

    def _mark_failed(self, job: ProcessingJob, exc: Exception) -> None:
        self.job_repository.session.rollback()
        job.status = "failed"
        job.error_message = str(exc)[:1000]
        job.completed_at = datetime.now(UTC)
        job.updated_at = datetime.now(UTC)
        self.job_repository.session.commit()

    async def _extract_memories(self, transcript: Transcript) -> MemoryExtractionResponse:
        response = await self.llm_service.complete_structured(
            messages=[
                {"role": "system", "content": self.prompt_text},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "transcript_id": transcript.id,
                            "current_timestamp": datetime.now(UTC).isoformat(),
                            "transcript": transcript.content,
                        }
                    ),
                },
            ],
            schema=MemoryExtractionResponse,
            temperature=0,
            max_completion_tokens=2048,
        )
        return MemoryExtractionResponse.model_validate(response)

    async def _write_memory_files(
        self,
        transcript: Transcript,
        extraction: MemoryExtractionResponse,
    ) -> int:
        candidates_by_path: dict[str, list[MemoryCandidate]] = {}
        for memory in extraction.memories:
            if memory.merge_intent == "skip":
                continue
            candidates_by_path.setdefault(memory.suggested_path, []).append(memory)

        for path, candidates in candidates_by_path.items():
            await self._write_memory_file(transcript, path, candidates)

        return len(candidates_by_path)

    async def _write_memory_file(
        self,
        transcript: Transcript,
        path: str,
        candidates: list[MemoryCandidate],
    ) -> None:
        memory_file = self.memory_file_repository.find_by_path(path)
        if memory_file is None:
            memory_file = MemoryFile(
                id=self._new_memory_file_id(),
                path=path,
                object_key=self._object_key_for_path(path),
                content_text="",
                source_transcript_ids=[],
            )
            self.memory_file_repository.add(memory_file)

        source_transcript_ids = list(
            dict.fromkeys([*memory_file.source_transcript_ids, transcript.id])
        )
        content_text = self._render_memory_file(
            memory_file=memory_file,
            candidates=candidates,
            source_transcript_ids=source_transcript_ids,
        )
        stored_object = await self.object_storage.upload_bytes(
            key=memory_file.object_key,
            body=content_text.encode("utf-8"),
            content_type="text/markdown; charset=utf-8",
            metadata={"transcript_id": transcript.id},
        )

        memory_file.etag = stored_object.etag
        memory_file.size_bytes = len(content_text.encode("utf-8"))
        memory_file.schema_version = 1
        memory_file.content_text = content_text
        memory_file.line_count = len(content_text.splitlines())
        memory_file.source_transcript_ids = source_transcript_ids
        memory_file.updated_at = datetime.now(UTC)
        self.memory_file_repository.session.commit()

    def _render_memory_file(
        self,
        *,
        memory_file: MemoryFile,
        candidates: list[MemoryCandidate],
        source_transcript_ids: list[str],
    ) -> str:
        now = datetime.now(UTC).isoformat()
        front_matter = [
            "---",
            f"memory_file_id: {memory_file.id}",
            f"path: {memory_file.path}",
            "prompt_name: memory-extractor",
            f"updated_at: {now}",
            "source_transcript_ids:",
            *[f"  - {transcript_id}" for transcript_id in source_transcript_ids],
            "---",
            "",
            f"# {self._title_for_path(memory_file.path)}",
        ]
        sections = [self._render_memory_section(candidate) for candidate in candidates]
        return "\n".join([*front_matter, "", *sections]).strip() + "\n"

    def _render_memory_section(self, candidate: MemoryCandidate) -> str:
        tags = ", ".join(candidate.tags)
        return "\n".join(
            [
                f"## {candidate.title}",
                "",
                candidate.summary,
                "",
                f"- Type: {candidate.type}",
                f"- Stability: {candidate.stability}",
                f"- Confidence: {candidate.confidence:.2f}",
                f"- Evidence: {candidate.evidence}",
                f"- Tags: {tags}",
            ]
        )

    def _object_key_for_path(self, path: str) -> str:
        return f"memories/{path.lstrip('/')}"

    def _title_for_path(self, path: str) -> str:
        stem = Path(path).stem
        return stem.replace("-", " ").title()

    def _new_memory_file_id(self) -> str:
        return f"mf_{uuid4().hex[:26]}"


def load_memory_extractor_prompt() -> str:
    return (ROOT_DIR / "prompts" / "memory_extractor.md").read_text(
        encoding="utf-8"
    )


def create_memory_generation_service(
    *,
    transcript_repository: TranscriptRepository,
    job_repository: ProcessingJobRepository,
    memory_file_repository: MemoryFileRepository,
    object_storage: ObjectStorageService,
    settings: Settings | None = None,
) -> MemoryGenerationService:
    settings = settings or get_settings()
    llm_service: StructuredLLMService
    if settings.use_fake_llm:
        llm_service = FakeMemoryLLMService()
    else:
        llm_service = OpenRouterLLMService(settings=settings)

    return MemoryGenerationService(
        transcript_repository=transcript_repository,
        job_repository=job_repository,
        memory_file_repository=memory_file_repository,
        object_storage=object_storage,
        llm_service=llm_service,
        prompt_text=load_memory_extractor_prompt(),
    )
