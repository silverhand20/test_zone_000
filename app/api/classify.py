import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.schemas import ClassificationResponse
from app.services.classification_service import ClassificationService, LLMUnavailableError
from app.services.eml_parser import InvalidEmailError

router = APIRouter(prefix="/classify", tags=["classify"])

_MAX_UPLOAD_EXCEEDED = "File exceeds maximum allowed size"
_CHUNK_SIZE = 65536


async def _get_service(
    session: AsyncSession = Depends(get_db),
) -> ClassificationService:
    return ClassificationService(session)


async def _read_limited(file: UploadFile, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while chunk := await file.read(_CHUNK_SIZE):
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=_MAX_UPLOAD_EXCEEDED,
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.post(
    "/",
    status_code=status.HTTP_201_CREATED,
    response_model=ClassificationResponse,
    responses={
        201: {"description": "New file — classification performed."},
        200: {"description": "Duplicate file — existing record returned, no LLM call."},
        422: {"description": "Invalid `.eml` file or file exceeds size limit."},
        503: {"description": "LLM service temporarily unavailable."},
    },
    summary="Classify an .eml file",
    description=(
        "Upload a raw `.eml` file. The service computes its SHA-256 hash and checks "
        "for an existing record:\n\n"
        "- **New file** → parse, call Gemini, persist → `201 Created`\n"
        "- **Duplicate** → return stored result immediately → `200 OK`\n"
        "- **Invalid** → `422 Unprocessable Entity`\n"
        "- **LLM unavailable** → `503 Service Unavailable`"
    ),
)
async def classify_email(
    file: UploadFile,
    response: Response,
    service: ClassificationService = Depends(_get_service),
) -> ClassificationResponse:
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    raw_bytes = await _read_limited(file, max_bytes)

    try:
        record, is_new = await service.classify(raw_bytes)
    except InvalidEmailError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except LLMUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "message": "LLM service temporarily unavailable, please retry later",
                "record_id": str(exc.record_id),
                "status": "failed",
            },
            headers={"Retry-After": "30"},
        ) from exc

    if not is_new:
        response.status_code = status.HTTP_200_OK

    return ClassificationResponse.model_validate(record)


@router.get(
    "/{record_id}/",
    status_code=status.HTTP_200_OK,
    response_model=ClassificationResponse,
    responses={
        200: {"description": "Classification record found."},
        404: {"description": "No record with the given ID."},
    },
    summary="Get classification by ID",
    description="Retrieve a previously stored classification result by its UUID.",
)
async def get_classification(
    record_id: uuid.UUID,
    service: ClassificationService = Depends(_get_service),
) -> ClassificationResponse:
    record = await service.get_by_id(record_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Classification not found",
        )
    return ClassificationResponse.model_validate(record)
