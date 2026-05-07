from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.eml_parser import ParsedEmail
from app.services.llm_classifier import (
    LLMClassificationError,
    LLMClassificationResult,
    _get_provider,
    classify_email,
    review_low_confidence,
)

_RESULT = LLMClassificationResult(
    category="spam",
    confidence=0.95,
    reasoning="test",
    signals=["signal"],
)

_EMAIL = ParsedEmail(
    from_email="a@example.com",
    to_email="b@example.com",
    subject="Hi",
    date="Wed, 07 May 2026 10:00:00 +0000",
    text_body="Hello",
    html_body=None,
)


@pytest.fixture
def mock_provider(mocker) -> MagicMock:
    provider = AsyncMock()
    mocker.patch("app.services.llm_classifier._get_provider", return_value=provider)
    return provider


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------


async def test_classify_email_calls_provider_classify(mock_provider):
    mock_provider.classify.return_value = _RESULT
    result = await classify_email(_EMAIL)
    assert result == _RESULT
    mock_provider.classify.assert_called_once_with(_EMAIL)


async def test_review_low_confidence_calls_provider_review(mock_provider):
    mock_provider.review.return_value = _RESULT
    result = await review_low_confidence(_EMAIL, _RESULT)
    assert result == _RESULT
    mock_provider.review.assert_called_once_with(_EMAIL, _RESULT)


# ---------------------------------------------------------------------------
# Provider factory
# ---------------------------------------------------------------------------


def test_get_provider_gemini_returns_gemini_provider(mocker):
    mocker.patch("app.services.providers.gemini._make_client", return_value=MagicMock())
    from app.services.providers.gemini import GeminiProvider
    provider = _get_provider()
    assert isinstance(provider, GeminiProvider)


def test_get_provider_missing_gemini_key_raises(mocker):
    mocker.patch.object(__import__("app.config", fromlist=["settings"]).settings, "gemini_api_key", "")
    with pytest.raises(LLMClassificationError, match="GEMINI_API_KEY"):
        _get_provider()


def test_get_provider_unknown_provider_raises(mocker):
    mocker.patch.object(__import__("app.config", fromlist=["settings"]).settings, "llm_provider", "groq")
    with pytest.raises(LLMClassificationError, match="Unknown LLM provider"):
        _get_provider()
