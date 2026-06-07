from fastapi import APIRouter

from backend.api import routes_health, routes_transcripts


api_router = APIRouter(prefix="/api")
api_router.include_router(routes_health.router)
api_router.include_router(routes_transcripts.router)
