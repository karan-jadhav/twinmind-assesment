import anyio

from backend.db.session import get_session_factory
from backend.repositories.memory_files import MemoryFileRepository
from backend.repositories.processing_jobs import ProcessingJobRepository
from backend.repositories.transcripts import TranscriptRepository
from backend.services.memory_generation import (
    create_memory_generation_service,
)
from backend.services.object_storage import ObjectStorageService
from backend.worker.celery_app import celery_app


@celery_app.task(name="backend.worker.ping")
def worker_ping() -> str:
    return "pong"


@celery_app.task(name="backend.worker.generate_memories")
def generate_memories(job_id: str) -> dict[str, object]:
    return anyio.run(run_memory_generation_job, job_id)


async def run_memory_generation_job(job_id: str) -> dict[str, object]:
    with get_session_factory()() as session:
        transcript_repository = TranscriptRepository(session)
        job_repository = ProcessingJobRepository(session)
        memory_file_repository = MemoryFileRepository(session)
        service = create_memory_generation_service(
            transcript_repository=transcript_repository,
            job_repository=job_repository,
            memory_file_repository=memory_file_repository,
            object_storage=ObjectStorageService(),
        )
        result = await service.process_job(job_id)
        return result.model_dump()
