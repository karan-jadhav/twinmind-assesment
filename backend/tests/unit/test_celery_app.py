from backend.config import Settings
import backend.worker.tasks as task_module
from backend.worker.celery_app import create_celery_app
from backend.worker.tasks import generate_memories, worker_ping


def test_create_celery_app_uses_redis_settings():
    settings = Settings(
        redis_url="redis://queue.example.internal:6379/3",
        celery_result_backend_url="redis://results.example.internal:6379/4",
    )

    app = create_celery_app(settings)

    assert app.main == "twinmind"
    assert app.conf.broker_url == settings.redis_url
    assert app.conf.result_backend == settings.celery_result_backend_url
    assert app.conf.task_serializer == "json"
    assert app.conf.result_serializer == "json"
    assert app.conf.accept_content == ("json",)
    assert "backend.worker.tasks" in app.conf.include


def test_worker_ping_task_is_registered():
    app = create_celery_app(Settings())

    assert "backend.worker.ping" in app.tasks
    assert worker_ping.run() == "pong"


def test_generate_memories_task_is_registered():
    app = create_celery_app(Settings())

    assert "backend.worker.generate_memories" in app.tasks


def test_generate_memories_task_runs_memory_generation(monkeypatch):
    async def fake_run_memory_generation_job(job_id: str):
        return {
            "job_id": job_id,
            "status": "completed",
            "memory_file_count": 1,
        }

    monkeypatch.setattr(
        task_module,
        "run_memory_generation_job",
        fake_run_memory_generation_job,
    )

    assert generate_memories.run("job_123") == {
        "job_id": "job_123",
        "status": "completed",
        "memory_file_count": 1,
    }
