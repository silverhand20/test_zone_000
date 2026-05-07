"""initial

Revision ID: 0001
Revises:
Create Date: 2026-05-07

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "classification_record",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error_type", sa.String(30), nullable=True),
        sa.Column("category", sa.String(30), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("reasoning", sa.Text(), nullable=True),
        sa.Column("signals", postgresql.ARRAY(sa.Text()), nullable=True),
        sa.Column(
            "reviewed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("content_hash", name="uq_classification_record_content_hash"),
        sa.CheckConstraint(
            "status IN ('pending', 'classified', 'failed')",
            name="ck_classification_record_status",
        ),
        sa.CheckConstraint(
            "error_type IN ('invalid_eml', 'llm_error') OR error_type IS NULL",
            name="ck_classification_record_error_type",
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="ck_classification_record_confidence",
        ),
        sa.CheckConstraint(
            "category IN ('spam','phishing','newsletter','transactional','personal','automated')"
            " OR category IS NULL",
            name="ck_classification_record_category",
        ),
    )


def downgrade() -> None:
    op.drop_table("classification_record")
