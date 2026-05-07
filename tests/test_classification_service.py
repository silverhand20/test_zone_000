import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.classification_service import ClassificationService, LLMUnavailableError
from app.services.eml_parser import InvalidEmailError
from app.services.llm_classifier import LLMClassificationError, LLMClassificationResult

_RAW = b"raw eml bytes"


def _record(status: str = "pending", error_type: str | None = None) -> MagicMock:
    r = MagicMock()
    r.id = uuid.uuid4()
    r.status = status
    r.error_type = error_type
    return r


def _llm_result(confidence: float = 0.9) -> LLMClassificationResult:
    return LLMClassificationResult(
        category="spam",
        confidence=confidence,
        reasoning="test reasoning",
        signals=["signal"],
    )


@pytest.fixture
def session() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def mock_repo(mocker) -> AsyncMock:
    repo = AsyncMock()
    mocker.patch(
        "app.services.classification_service.ClassificationRepository",
        return_value=repo,
    )
    return repo


@pytest.fixture
def service(session, mock_repo) -> ClassificationService:
    return ClassificationService(session)


# ---------------------------------------------------------------------------
# Duplicate (is_new=False)
# ---------------------------------------------------------------------------


async def test_duplicate_classified_returns_existing_without_parsing(mocker, service, session, mock_repo):
    existing = _record(status="classified")
    mock_repo.create_pending_or_get_existing.return_value = (existing, False)
    mock_parse = mocker.patch("app.services.classification_service.parse_eml")

    record, is_new = await service.classify(_RAW)

    assert is_new is False
    assert record is existing
    mock_parse.assert_not_called()
    mock_repo.mark_classified.assert_not_called()


async def test_duplicate_pending_returns_existing(service, mock_repo):
    existing = _record(status="pending")
    mock_repo.create_pending_or_get_existing.return_value = (existing, False)

    record, is_new = await service.classify(_RAW)

    assert is_new is False
    assert record is existing


async def test_duplicate_failed_llm_returns_existing(service, mock_repo):
    existing = _record(status="failed", error_type="llm_error")
    mock_repo.create_pending_or_get_existing.return_value = (existing, False)

    record, is_new = await service.classify(_RAW)

    assert is_new is False
    assert record is existing


async def test_duplicate_failed_invalid_raises_invalid_email_error(service, mock_repo):
    existing = _record(status="failed", error_type="invalid_eml")
    mock_repo.create_pending_or_get_existing.return_value = (existing, False)

    with pytest.raises(InvalidEmailError):
        await service.classify(_RAW)


# ---------------------------------------------------------------------------
# New record — happy path
# ---------------------------------------------------------------------------


async def test_new_valid_email_calls_mark_classified(mocker, service, session, mock_repo):
    pending = _record()
    mock_repo.create_pending_or_get_existing.return_value = (pending, True)
    mocker.patch("app.services.classification_service.parse_eml", return_value=MagicMock())
    mocker.patch(
        "app.services.classification_service.classify_email",
        return_value=_llm_result(0.9),
    )

    record, is_new = await service.classify(_RAW)

    assert is_new is True
    mock_repo.mark_classified.assert_called_once()
    session.commit.assert_called()
    session.refresh.assert_called_with(pending)


async def test_new_valid_email_reviewed_false_when_confidence_high(mocker, service, session, mock_repo):
    mock_repo.create_pending_or_get_existing.return_value = (_record(), True)
    mocker.patch("app.services.classification_service.parse_eml", return_value=MagicMock())
    mocker.patch(
        "app.services.classification_service.classify_email",
        return_value=_llm_result(confidence=0.9),
    )

    await service.classify(_RAW)

    _, kwargs = mock_repo.mark_classified.call_args
    assert kwargs["reviewed"] is False


# ---------------------------------------------------------------------------
# New record — invalid .eml
# ---------------------------------------------------------------------------


async def test_invalid_eml_marks_failed_and_raises(mocker, service, session, mock_repo):
    pending = _record()
    mock_repo.create_pending_or_get_existing.return_value = (pending, True)
    mocker.patch(
        "app.services.classification_service.parse_eml",
        side_effect=InvalidEmailError("bad file"),
    )

    with pytest.raises(InvalidEmailError):
        await service.classify(_RAW)

    mock_repo.mark_failed.assert_called_once_with(pending.id, error_type="invalid_eml")
    mock_repo.mark_classified.assert_not_called()


# ---------------------------------------------------------------------------
# New record — LLM failure
# ---------------------------------------------------------------------------


async def test_llm_failure_marks_failed_and_raises_unavailable(mocker, service, session, mock_repo):
    pending = _record()
    mock_repo.create_pending_or_get_existing.return_value = (pending, True)
    mocker.patch("app.services.classification_service.parse_eml", return_value=MagicMock())
    mocker.patch(
        "app.services.classification_service.classify_email",
        side_effect=LLMClassificationError("timeout"),
    )

    with pytest.raises(LLMUnavailableError) as exc_info:
        await service.classify(_RAW)

    assert exc_info.value.record_id == pending.id
    mock_repo.mark_failed.assert_called_once_with(pending.id, error_type="llm_error")
    mock_repo.mark_classified.assert_not_called()


# ---------------------------------------------------------------------------
# Low-confidence review pass
# ---------------------------------------------------------------------------


async def test_low_confidence_triggers_review_and_sets_reviewed_true(mocker, service, session, mock_repo):
    mock_repo.create_pending_or_get_existing.return_value = (_record(), True)
    mocker.patch("app.services.classification_service.parse_eml", return_value=MagicMock())
    mocker.patch(
        "app.services.classification_service.classify_email",
        return_value=_llm_result(confidence=0.5),  # below 0.75 threshold
    )
    mock_review = mocker.patch(
        "app.services.classification_service.review_low_confidence",
        return_value=_llm_result(confidence=0.88),
    )

    await service.classify(_RAW)

    mock_review.assert_called_once()
    _, kwargs = mock_repo.mark_classified.call_args
    assert kwargs["reviewed"] is True


async def test_high_confidence_skips_review(mocker, service, session, mock_repo):
    mock_repo.create_pending_or_get_existing.return_value = (_record(), True)
    mocker.patch("app.services.classification_service.parse_eml", return_value=MagicMock())
    mocker.patch(
        "app.services.classification_service.classify_email",
        return_value=_llm_result(confidence=0.95),  # above 0.75 threshold
    )
    mock_review = mocker.patch(
        "app.services.classification_service.review_low_confidence"
    )

    await service.classify(_RAW)

    mock_review.assert_not_called()
    _, kwargs = mock_repo.mark_classified.call_args
    assert kwargs["reviewed"] is False
