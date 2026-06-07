from celery import Celery

from backend.config import Settings, get_settings


def create_celery_app(settings: Settings | None = None) -> Celery:
    settings = settings or get_settings()

    app = Celery(
        settings.app_name,
        broker=settings.redis_url,
        backend=settings.celery_result_backend_url,
        include=("backend.worker.tasks",),
    )
    app.conf.update(
        task_serializer="json",
        result_serializer="json",
        accept_content=("json",),
        timezone="UTC",
        enable_utc=True,
        task_track_started=True,
        worker_prefetch_multiplier=1,
    )

    return app


celery_app = create_celery_app()

