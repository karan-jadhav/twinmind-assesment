from fastapi import APIRouter, HTTPException, status
from fastapi.responses import JSONResponse

from backend.api.dependencies import TranscriptServiceDep
from backend.schemas.transcripts import (
    TranscriptCreateRequest,
    TranscriptCreateResponse,
    TranscriptJobStatusResponse,
)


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


@router.get(
    "/transcripts/jobs/{job_id}",
    response_model=TranscriptJobStatusResponse,
)
async def get_transcript_job_status(
    job_id: str,
    service: TranscriptServiceDep,
) -> TranscriptJobStatusResponse:
    response = service.get_job_status(job_id)
    if response is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )

    return response
