from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.db.base import Base
from backend.db.models import MemoryFile
from backend.repositories.memory_files import MemoryFileRepository


def test_memory_file_repository_finds_relevant_files_with_sqlite_fallback():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    with session_factory() as session:
        remote_backend = MemoryFile(
            id="mf_remote",
            path="/preferences/work/remote-backend.md",
            object_key="memories/preferences/work/remote-backend.md",
            content_text="The user prefers remote backend roles.",
            source_transcript_ids=[],
        )
        python_tools = MemoryFile(
            id="mf_python",
            path="/preferences/tools/python.md",
            object_key="memories/preferences/tools/python.md",
            content_text="The user prefers Python tooling.",
            source_transcript_ids=[],
        )
        session.add_all([remote_backend, python_tools])
        session.commit()

        repository = MemoryFileRepository(session)
        results = repository.find_relevant("remote backend preference", limit=1)

    assert [memory_file.id for memory_file in results] == ["mf_remote"]


def test_memory_file_repository_finds_files_by_path_prefix():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    with session_factory() as session:
        banana = MemoryFile(
            id="mf_banana",
            path="/preferences/food/banana.md",
            object_key="memories/preferences/food/banana.md",
            content_text="The user likes bananas.",
            source_transcript_ids=[],
        )
        remote_backend = MemoryFile(
            id="mf_remote",
            path="/preferences/work/remote-backend.md",
            object_key="memories/preferences/work/remote-backend.md",
            content_text="The user prefers remote backend roles.",
            source_transcript_ids=[],
        )
        session.add_all([banana, remote_backend])
        session.commit()

        repository = MemoryFileRepository(session)
        results = repository.find_by_path_prefix("/preferences/food/")

    assert [memory_file.id for memory_file in results] == ["mf_banana"]
