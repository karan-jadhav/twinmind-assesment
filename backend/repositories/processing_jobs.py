from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import ProcessingJob


class ProcessingJobRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, job: ProcessingJob) -> ProcessingJob:
        self.session.add(job)
        return job

    def get(self, job_id: str) -> ProcessingJob | None:
        return self.session.get(ProcessingJob, job_id)

    def find_latest_for_transcript(self, transcript_id: str) -> ProcessingJob | None:
        statement = (
            select(ProcessingJob)
            .where(ProcessingJob.transcript_id == transcript_id)
            .order_by(ProcessingJob.created_at.desc())
            .limit(1)
        )
        return self.session.scalar(statement)
