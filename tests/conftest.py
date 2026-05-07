import asyncio
import os
import uuid
from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

# Must be set before any app module is imported so Settings() succeeds.
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
os.environ.setdefault("GEMINI_API_KEY", "test-key")

from app.database import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services.llm_classifier import LLMClassificationResult  # noqa: E402


class _InMemoryRepo:
    """Concurrent-safe in-memory stub for ClassificationRepository."""

    def __init__(self) -> None:
        self._store: dict[str, MagicMock] = {}
        self._by_id: dict[uuid.UUID, MagicMock] = {}
        self._lock = asyncio.Lock()

    def _make_record(self, content_hash: str) -> MagicMock:
        r = MagicMock()
        r.id = uuid.uuid4()
        r.status = "pending"
        r.error_type = None
        r.category = None
        r.confidence = None
        r.reasoning = None
        r.signals = []
        r.reviewed = False
        r.content_hash = content_hash
        return r

    async def create_pending_or_get_existing(
        self, content_hash: str
    ) -> tuple[MagicMock, bool]:
        async with self._lock:
            if content_hash in self._store:
                return self._store[content_hash], False
            record = self._make_record(content_hash)
            self._store[content_hash] = record
            self._by_id[record.id] = record
            return record, True

    async def get_by_id(self, record_id: uuid.UUID) -> MagicMock | None:
        return self._by_id.get(record_id)

    async def mark_classified(
        self,
        record_id: uuid.UUID,
        category: str,
        confidence: float,
        reasoning: str | None,
        signals: list[str],
        reviewed: bool = False,
    ) -> None:
        record = self._by_id.get(record_id)
        if record:
            record.status = "classified"
            record.error_type = None
            record.category = category
            record.confidence = confidence
            record.reasoning = reasoning
            record.signals = signals
            record.reviewed = reviewed

    async def mark_failed(self, record_id: uuid.UUID, *, error_type: str) -> None:
        record = self._by_id.get(record_id)
        if record:
            record.status = "failed"
            record.error_type = error_type


@pytest.fixture
def in_memory_repo() -> _InMemoryRepo:
    return _InMemoryRepo()


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def patched_repo(in_memory_repo: _InMemoryRepo) -> _InMemoryRepo:
    with patch(
        "app.services.classification_service.ClassificationRepository",
        return_value=in_memory_repo,
    ):
        yield in_memory_repo


@pytest.fixture
def patched_llm(mocker) -> MagicMock:
    result = LLMClassificationResult(
        category="personal",
        confidence=0.95,
        reasoning="looks personal",
        signals=["informal tone"],
    )
    return mocker.patch(
        "app.services.classification_service.classify_email",
        return_value=result,
    )


@pytest_asyncio.fixture
async def client(
    mock_session: AsyncMock, patched_repo: _InMemoryRepo
) -> AsyncGenerator[AsyncClient, None]:
    async def _override_get_db() -> AsyncGenerator:
        yield mock_session

    app.dependency_overrides[get_db] = _override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()
