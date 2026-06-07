from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import MemoryFile


class MemoryFileRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, memory_file: MemoryFile) -> MemoryFile:
        self.session.add(memory_file)
        return memory_file

    def find_by_path(self, path: str) -> MemoryFile | None:
        statement = select(MemoryFile).where(MemoryFile.path == path)
        return self.session.scalar(statement)
