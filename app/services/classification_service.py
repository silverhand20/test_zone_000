import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import ClassificationRecord
from app.repository import ClassificationRepository
from app.services.eml_parser import InvalidEmailError, parse_eml
from app.services.hashing import calculate_sha256
from app.services.llm_classifier import (
    LLMClassificationError,
    classify_email,
    review_low_confidence,
)

logger = logging.getLogger(__name__)


class LLMUnavailableError(Exception):
    def __init__(self, message: str, record_id: uuid.UUID) -> None:
        super().__init__(message)
        self.record_id = record_id


class ClassificationService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = ClassificationRepository(session)

    async def classify(self, raw_bytes: bytes) -> tuple[ClassificationRecord, bool]:
        content_hash = calculate_sha256(raw_bytes)
        record, is_new = await self._repo.create_pending_or_get_existing(content_hash)
        await self._session.commit()

        if not is_new:
            if record.status == "failed" and record.error_type == "invalid_eml":
                raise InvalidEmailError("File was previously determined to be invalid")
            return record, False

        try:
            parsed = parse_eml(raw_bytes)
        except InvalidEmailError:
            await self._repo.mark_failed(record.id, error_type="invalid_eml")
            await self._session.commit()
            raise

        reviewed = False
        try:
            result = await classify_email(parsed)
            if result.confidence < settings.low_confidence_threshold:
                result = await review_low_confidence(parsed, result)
                reviewed = True
        except LLMClassificationError as exc:
            logger.error("LLM classification failed for record %s: %s", record.id, exc)
            await self._repo.mark_failed(record.id, error_type="llm_error")
            await self._session.commit()
            raise LLMUnavailableError("LLM temporarily unavailable", record_id=record.id) from exc

        await self._repo.mark_classified(
            record.id,
            category=result.category,
            confidence=result.confidence,
            reasoning=result.reasoning,
            signals=result.signals,
            reviewed=reviewed,
        )
        await self._session.commit()
        await self._session.refresh(record)
        return record, True

    async def get_by_id(self, record_id: uuid.UUID) -> ClassificationRecord | None:
        return await self._repo.get_by_id(record_id)
