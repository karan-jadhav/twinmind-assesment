from fastapi import FastAPI

from backend.api import routes_health, routes_transcripts
from backend.api.router import api_router
from backend.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name)

    app.include_router(routes_health.router)
    app.include_router(routes_transcripts.router)
    app.include_router(api_router)

    return app


app = create_app()
