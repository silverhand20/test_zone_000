import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ClassificationRecord


class ClassificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_pending_or_get_existing(
        self, content_hash: str
    ) -> tuple[ClassificationRecord, bool]:
        now = datetime.now(timezone.utc)
        stmt = (
            pg_insert(ClassificationRecord)
            .values(
                id=uuid.uuid4(),
                content_hash=content_hash,
                status="pending",
                reviewed=False,
                created_at=now,
                updated_at=now,
            )
            .on_conflict_do_nothing(index_elements=["content_hash"])
            .returning(ClassificationRecord)
        )
        result = await self._session.execute(stmt)
        record = result.scalars().first()
        if record is not None:
            return record, True

        existing = await self._get_by_hash(content_hash)
        if existing is None:
            raise RuntimeError(
                f"INSERT conflicted on content_hash={content_hash!r} but row not found"
            )
        return existing, False

    async def get_by_id(self, record_id: uuid.UUID) -> ClassificationRecord | None:
        result = await self._session.execute(
            select(ClassificationRecord).where(ClassificationRecord.id == record_id)
        )
        return result.scalars().first()

    async def mark_classified(
        self,
        record_id: uuid.UUID,
        category: str,
        confidence: float,
        reasoning: str | None,
        signals: list[str],
        reviewed: bool = False,
    ) -> None:
        await self._session.execute(
            update(ClassificationRecord)
            .where(ClassificationRecord.id == record_id)
            .values(
                status="classified",
                category=category,
                confidence=confidence,
                reasoning=reasoning,
                signals=signals,
                reviewed=reviewed,
                updated_at=datetime.now(timezone.utc),
            )
        )

    async def mark_failed(self, record_id: uuid.UUID, *, error_type: str) -> None:
        await self._session.execute(
            update(ClassificationRecord)
            .where(ClassificationRecord.id == record_id)
            .values(
                status="failed",
                error_type=error_type,
                updated_at=datetime.now(timezone.utc),
            )
        )

    async def _get_by_hash(self, content_hash: str) -> ClassificationRecord | None:
        result = await self._session.execute(
            select(ClassificationRecord).where(
                ClassificationRecord.content_hash == content_hash
            )
        )
        return result.scalars().first()
