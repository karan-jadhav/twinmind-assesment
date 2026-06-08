from collections.abc import Sequence
from datetime import UTC, datetime
import json
import logging
from pathlib import Path
from time import perf_counter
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
from backend.schemas.memories import (
    MemoryCandidate,
    MemoryExtractionResponse,
    MemoryFileOperation,
    MemoryPlanResponse,
)
from backend.services.object_storage import ObjectStorageService, StoredObject


logger = logging.getLogger(__name__)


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

    async def delete_object(self, *, key: str) -> None: ...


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
        if schema is MemoryPlanResponse:
            plan_input = prompt_input
            operations = []
            existing_by_path = {
                memory_file["path"]: memory_file
                for memory_file in plan_input["existing_memory_files"]
            }
            for item in plan_input["new_memories"]:
                memory = item["memory"]
                path = memory["suggested_path"]
                existing = existing_by_path.get(path)
                if existing is None:
                    markdown = self._render_fake_markdown(path, memory)
                    action = "create"
                else:
                    markdown = (
                        f"{existing['content_text'].strip()}\n\n"
                        f"## {memory['title']}\n\n{memory['summary']}\n"
                    )
                    action = "update"
                operations.append(
                    {
                        "action": action,
                        "path": path,
                        "markdown": markdown,
                        "reason": "Fake local memory plan.",
                        "change_summary": ["Applied fake local memory operation."],
                        "source_memory_indexes": [item["index"]],
                    }
                )
            return schema.model_validate(
                {
                    "operations": operations,
                }
            )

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
                        "suggested_path": "/preferences/work/transcript-preferences.md",
                        "initial_markdown": self._render_fake_markdown(
                            "/preferences/work/transcript-preferences.md",
                            {
                                "title": "Transcript preference",
                                "summary": (
                                    "The transcript includes a durable user "
                                    "preference."
                                ),
                            },
                        ),
                        "tags": ["preference", "transcript"],
                        "merge_intent": "append",
                    }
                ]
            }
        )

    def _render_fake_markdown(self, path: str, memory: dict[str, object]) -> str:
        title = Path(path).stem.replace("-", " ").title()
        return (
            "---\n"
            f"path: {path}\n"
            "prompt_name: memory-extractor\n"
            "source_transcript_ids: []\n"
            "---\n\n"
            f"# {title}\n\n"
            f"## {memory['title']}\n\n"
            f"{memory['summary']}\n"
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
        merger_prompt_text: str,
    ) -> None:
        self.transcript_repository = transcript_repository
        self.job_repository = job_repository
        self.memory_file_repository = memory_file_repository
        self.object_storage = object_storage
        self.llm_service = llm_service
        self.prompt_text = prompt_text
        self.merger_prompt_text = merger_prompt_text

    async def process_job(self, job_id: str) -> MemoryGenerationResult:
        started_at = perf_counter()
        job = self._get_job(job_id)
        self._mark_processing(job)
        logger.info(
            "memory_generation.job.started job_id=%s transcript_id=%s",
            job.id,
            job.transcript_id,
        )

        try:
            transcript = self._get_transcript(job.transcript_id)
            extraction_started_at = perf_counter()
            extraction = await self._extract_memories(transcript)
            logger.info(
                "memory_generation.extraction.completed "
                "job_id=%s transcript_id=%s memory_count=%s duration_ms=%s",
                job.id,
                transcript.id,
                len(extraction.memories),
                self._duration_ms(extraction_started_at),
            )
            memory_file_count = await self._plan_and_apply_memory_operations(
                transcript,
                extraction,
            )
            self._mark_completed(job)
            logger.info(
                "memory_generation.job.completed "
                "job_id=%s transcript_id=%s memory_file_count=%s duration_ms=%s",
                job.id,
                transcript.id,
                memory_file_count,
                self._duration_ms(started_at),
            )
            return MemoryGenerationResult(
                job_id=job.id,
                status=job.status,
                memory_file_count=memory_file_count,
            )
        except Exception as exc:
            self._mark_failed(job, exc)
            logger.exception(
                "memory_generation.job.failed job_id=%s duration_ms=%s",
                job_id,
                self._duration_ms(started_at),
            )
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
            max_completion_tokens=4096,
        )
        return MemoryExtractionResponse.model_validate(response)

    async def _plan_and_apply_memory_operations(
        self,
        transcript: Transcript,
        extraction: MemoryExtractionResponse,
    ) -> int:
        candidates = [
            memory for memory in extraction.memories if memory.merge_intent != "skip"
        ]
        if not candidates:
            logger.info(
                "memory_generation.planning.skipped "
                "transcript_id=%s reason=no_candidates",
                transcript.id,
            )
            return 0

        retrieval_started_at = perf_counter()
        relevant_files = self._retrieve_relevant_memory_files(candidates)
        logger.info(
            "memory_generation.retrieval.completed "
            "transcript_id=%s candidate_count=%s relevant_file_count=%s "
            "duration_ms=%s",
            transcript.id,
            len(candidates),
            len(relevant_files),
            self._duration_ms(retrieval_started_at),
        )
        planning_started_at = perf_counter()
        if self._can_create_without_planner(candidates, relevant_files):
            plan = self._create_initial_memory_plan(candidates)
            logger.info(
                "memory_generation.planning.skipped "
                "transcript_id=%s reason=no_relevant_files operation_count=%s "
                "duration_ms=%s",
                transcript.id,
                len(plan.operations),
                self._duration_ms(planning_started_at),
            )
        else:
            plan = await self._plan_memory_operations(
                transcript=transcript,
                candidates=candidates,
                relevant_files=relevant_files,
            )
            logger.info(
                "memory_generation.planning.completed "
                "transcript_id=%s operation_count=%s duration_ms=%s",
                transcript.id,
                len(plan.operations),
                self._duration_ms(planning_started_at),
            )

        write_count = 0
        for operation in plan.operations:
            operation_started_at = perf_counter()
            if operation.action == "skip":
                logger.info(
                    "memory_generation.operation.skipped "
                    "transcript_id=%s duration_ms=%s",
                    transcript.id,
                    self._duration_ms(operation_started_at),
                )
                continue
            await self._apply_memory_operation(transcript, operation)
            write_count += 1
            logger.info(
                "memory_generation.operation.completed "
                "transcript_id=%s action=%s path=%s duration_ms=%s",
                transcript.id,
                operation.action,
                operation.path,
                self._duration_ms(operation_started_at),
            )

        return write_count

    def _can_create_without_planner(
        self,
        candidates: list[MemoryCandidate],
        relevant_files: list[MemoryFile],
    ) -> bool:
        if relevant_files:
            return False

        candidate_paths = [candidate.suggested_path for candidate in candidates]
        return len(candidate_paths) == len(set(candidate_paths))

    def _create_initial_memory_plan(
        self,
        candidates: list[MemoryCandidate],
    ) -> MemoryPlanResponse:
        return MemoryPlanResponse(
            operations=[
                MemoryFileOperation(
                    action="create",
                    path=candidate.suggested_path,
                    markdown=candidate.initial_markdown,
                    reason="No relevant existing memory file found.",
                    change_summary=[f"Created initial memory file: {candidate.title}"],
                    source_memory_indexes=[index],
                )
                for index, candidate in enumerate(candidates)
            ]
        )

    async def _plan_memory_operations(
        self,
        *,
        transcript: Transcript,
        candidates: list[MemoryCandidate],
        relevant_files: list[MemoryFile],
    ) -> MemoryPlanResponse:
        response = await self.llm_service.complete_structured(
            messages=[
                {"role": "system", "content": self.merger_prompt_text},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "transcript_id": transcript.id,
                            "current_timestamp": datetime.now(UTC).isoformat(),
                            "new_memories": [
                                {
                                    "index": index,
                                    "memory": candidate.model_dump(),
                                }
                                for index, candidate in enumerate(candidates)
                            ],
                            "existing_memory_files": [
                                {
                                    "path": memory_file.path,
                                    "content_text": memory_file.content_text,
                                }
                                for memory_file in relevant_files
                            ],
                        }
                    ),
                },
            ],
            schema=MemoryPlanResponse,
            temperature=0,
            max_completion_tokens=4096,
        )
        return MemoryPlanResponse.model_validate(response)

    async def _apply_memory_operation(
        self,
        transcript: Transcript,
        operation: MemoryFileOperation,
    ) -> None:
        if operation.action == "delete":
            await self._delete_memory_file(operation.path)
            return

        if not operation.path or not operation.markdown:
            raise ValueError("create/update memory operations require path and markdown")

        memory_file = self.memory_file_repository.find_by_path(operation.path)
        if memory_file is None:
            memory_file = MemoryFile(
                id=self._new_memory_file_id(),
                path=operation.path,
                object_key=self._object_key_for_path(operation.path),
                content_text="",
                source_transcript_ids=[],
            )
            self.memory_file_repository.add(memory_file)

        source_transcript_ids = list(
            dict.fromkeys([*memory_file.source_transcript_ids, transcript.id])
        )
        content_text = operation.markdown
        upload_started_at = perf_counter()
        stored_object = await self.object_storage.upload_bytes(
            key=memory_file.object_key,
            body=content_text.encode("utf-8"),
            content_type="text/markdown; charset=utf-8",
            metadata={"transcript_id": transcript.id},
        )
        logger.info(
            "memory_generation.object.uploaded "
            "transcript_id=%s path=%s object_key=%s duration_ms=%s",
            transcript.id,
            operation.path,
            memory_file.object_key,
            self._duration_ms(upload_started_at),
        )

        memory_file.etag = stored_object.etag
        memory_file.size_bytes = len(content_text.encode("utf-8"))
        memory_file.schema_version = 1
        memory_file.content_text = content_text
        memory_file.line_count = len(content_text.splitlines())
        memory_file.source_transcript_ids = source_transcript_ids
        memory_file.updated_at = datetime.now(UTC)
        commit_started_at = perf_counter()
        self.memory_file_repository.session.commit()
        logger.info(
            "memory_generation.db.committed "
            "transcript_id=%s path=%s duration_ms=%s",
            transcript.id,
            operation.path,
            self._duration_ms(commit_started_at),
        )

    async def _delete_memory_file(self, path: str) -> None:
        memory_file = self.memory_file_repository.find_by_path(path)
        if memory_file is None:
            logger.info("memory_generation.object.delete_skipped path=%s", path)
            return

        delete_started_at = perf_counter()
        await self.object_storage.delete_object(key=memory_file.object_key)
        logger.info(
            "memory_generation.object.deleted path=%s object_key=%s duration_ms=%s",
            path,
            memory_file.object_key,
            self._duration_ms(delete_started_at),
        )
        self.memory_file_repository.delete(memory_file)
        commit_started_at = perf_counter()
        self.memory_file_repository.session.commit()
        logger.info(
            "memory_generation.db.delete_committed path=%s duration_ms=%s",
            path,
            self._duration_ms(commit_started_at),
        )

    def _retrieve_relevant_memory_files(
        self,
        candidates: list[MemoryCandidate],
    ) -> list[MemoryFile]:
        memory_files_by_path = {
            memory_file.path: memory_file
            for memory_file in self.memory_file_repository.find_relevant(
                self._retrieval_query(candidates),
                limit=8,
            )
        }

        for candidate in candidates:
            existing_memory_file = self.memory_file_repository.find_by_path(
                candidate.suggested_path
            )
            if existing_memory_file is not None:
                memory_files_by_path.setdefault(
                    existing_memory_file.path,
                    existing_memory_file,
                )

            for path_prefix in self._parent_path_prefixes(candidate.suggested_path):
                for memory_file in self.memory_file_repository.find_by_path_prefix(
                    path_prefix,
                    limit=8,
                ):
                    memory_files_by_path.setdefault(memory_file.path, memory_file)

        return list(memory_files_by_path.values())[:12]

    def _parent_path_prefixes(self, path: str) -> list[str]:
        parts = path.strip("/").split("/")
        prefixes = []
        for depth in range(len(parts) - 1, 1, -1):
            prefixes.append(f"/{'/'.join(parts[:depth])}/")
        return prefixes

    def _retrieval_query(self, candidates: list[MemoryCandidate]) -> str:
        return "\n".join(
            " ".join(
                [
                    candidate.suggested_path,
                    candidate.title,
                    candidate.summary,
                    candidate.evidence,
                    *candidate.tags,
                ]
            )
            for candidate in candidates
        )

    def _object_key_for_path(self, path: str) -> str:
        return f"memories/{path.lstrip('/')}"

    def _new_memory_file_id(self) -> str:
        return f"mf_{uuid4().hex[:26]}"

    def _duration_ms(self, started_at: float) -> int:
        return int((perf_counter() - started_at) * 1000)


def load_memory_extractor_prompt() -> str:
    return (ROOT_DIR / "prompts" / "memory_extractor.md").read_text(
        encoding="utf-8"
    )


def load_memory_merger_prompt() -> str:
    return (ROOT_DIR / "prompts" / "memory_merger.md").read_text(encoding="utf-8")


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
        merger_prompt_text=load_memory_merger_prompt(),
    )
