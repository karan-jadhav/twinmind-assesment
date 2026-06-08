from sqlalchemy import func, or_, select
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

    def find_by_path_prefix(self, path_prefix: str, *, limit: int = 8) -> list[MemoryFile]:
        statement = (
            select(MemoryFile)
            .where(MemoryFile.path.startswith(path_prefix))
            .order_by(MemoryFile.updated_at.desc())
            .limit(limit)
        )
        return list(self.session.scalars(statement).all())

    def delete(self, memory_file: MemoryFile) -> None:
        self.session.delete(memory_file)

    def find_relevant(self, query: str, *, limit: int = 8) -> list[MemoryFile]:
        query = query.strip()
        if not query:
            return []

        dialect_name = self.session.get_bind().dialect.name
        if dialect_name == "postgresql":
            relevance_score = func.greatest(
                func.similarity(MemoryFile.path, query),
                func.similarity(MemoryFile.content_text, query),
            )
            statement = (
                select(MemoryFile)
                .where(
                    or_(
                        MemoryFile.path.op("%")(query),
                        MemoryFile.content_text.op("%")(query),
                        MemoryFile.content_text.ilike(f"%{query}%"),
                    )
                )
                .order_by(relevance_score.desc(), MemoryFile.updated_at.desc())
                .limit(limit)
            )
            return list(self.session.scalars(statement).all())

        memory_files = list(self.session.scalars(select(MemoryFile)).all())
        query_terms = {term for term in query.lower().split() if term}

        def fallback_relevance_score(memory_file: MemoryFile) -> int:
            haystack = f"{memory_file.path} {memory_file.content_text}".lower()
            return sum(1 for term in query_terms if term in haystack)

        ranked = sorted(memory_files, key=fallback_relevance_score, reverse=True)
        return [
            memory_file
            for memory_file in ranked
            if fallback_relevance_score(memory_file) > 0
        ][:limit]
