from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from backend.api.dependencies import HealthServiceDep
from backend.schemas.health import HealthResponse


router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(service: HealthServiceDep) -> HealthResponse | JSONResponse:
    result = service.get_health()
    if result.status != "ok":
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=result.model_dump(),
        )

    return result
