from fastapi import APIRouter

from backend.api import routes_health


api_router = APIRouter(prefix="/api")
api_router.include_router(routes_health.router)

