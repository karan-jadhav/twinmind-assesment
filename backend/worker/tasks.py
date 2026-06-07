from backend.worker.celery_app import celery_app


@celery_app.task(name="backend.worker.ping")
def worker_ping() -> str:
    return "pong"

