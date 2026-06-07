from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from backend.api.dependencies import TranscriptServiceDep
from backend.schemas.transcripts import TranscriptCreateRequest, TranscriptCreateResponse


router = APIRouter(tags=["transcripts"])


@router.post(
    "/transcripts",
    response_model=TranscriptCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_transcript(
    request: TranscriptCreateRequest,
    service: TranscriptServiceDep,
) -> TranscriptCreateResponse | JSONResponse:
    response, created = await service.ingest_transcript(request)
    if not created:
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=response.model_dump(),
        )

    return response
