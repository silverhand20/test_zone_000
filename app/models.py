import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ClassificationRecord(Base):
    __tablename__ = "classification_record"
    __table_args__ = (
        UniqueConstraint("content_hash", name="uq_classification_record_content_hash"),
        CheckConstraint(
            "status IN ('pending', 'classified', 'failed')",
            name="ck_classification_record_status",
        ),
        CheckConstraint(
            "error_type IN ('invalid_eml', 'llm_error') OR error_type IS NULL",
            name="ck_classification_record_error_type",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="ck_classification_record_confidence",
        ),
        CheckConstraint(
            "category IN ('spam','phishing','newsletter','transactional','personal','automated')"
            " OR category IS NULL",
            name="ck_classification_record_category",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    error_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    category: Mapped[str | None] = mapped_column(String(30), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    reasoning: Mapped[str | None] = mapped_column(Text, nullable=True)
    signals: Mapped[list[str] | None] = mapped_column(ARRAY(Text), nullable=True)
    reviewed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
