from unittest.mock import AsyncMock, MagicMock

import pytest
from google.genai import errors as genai_errors

from app.services.eml_parser import ParsedEmail
from app.services.llm_classifier import LLMClassificationError, LLMClassificationResult
from app.services.providers.gemini import GeminiProvider

_VALID_ARGS = {
    "category": "spam",
    "confidence": 0.95,
    "reasoning": "Contains typical spam patterns",
    "signals": ["promotional language", "suspicious sender domain"],
}


@pytest.fixture
def sample_email() -> ParsedEmail:
    return ParsedEmail(
        from_email="sender@example.com",
        to_email="recipient@example.com",
        subject="Test subject",
        date="Tue, 06 May 2026 12:00:00 +0000",
        text_body="Test email body content.",
        html_body=None,
    )


# ---------------------------------------------------------------------------
# Mock helpers
# ---------------------------------------------------------------------------


def _fn_call_response(args: dict) -> MagicMock:
    fc = MagicMock()
    fc.name = "classify_email"
    fc.args = args
    part = MagicMock()
    part.function_call = fc
    content = MagicMock()
    content.parts = [part]
    candidate = MagicMock()
    candidate.content = content
    resp = MagicMock()
    resp.candidates = [candidate]
    return resp


def _no_fn_call_response() -> MagicMock:
    part = MagicMock()
    part.function_call = None
    content = MagicMock()
    content.parts = [part]
    candidate = MagicMock()
    candidate.content = content
    resp = MagicMock()
    resp.candidates = [candidate]
    return resp


def _empty_candidates_response() -> MagicMock:
    resp = MagicMock()
    resp.candidates = []
    return resp


def _patch_client(mocker, side_effect=None, return_value=None) -> MagicMock:
    mock_client = MagicMock()
    create = AsyncMock(side_effect=side_effect, return_value=return_value)
    mock_client.aio.models.generate_content = create
    mocker.patch("app.services.providers.gemini._make_client", return_value=mock_client)
    return mock_client


def _api_error(code: int) -> genai_errors.APIError:
    err = genai_errors.APIError.__new__(genai_errors.APIError)
    err.code = code
    err.status_code = code
    err.message = f"API error {code}"
    err.args = (f"API error {code}",)
    return err


# ---------------------------------------------------------------------------
# Basic classification
# ---------------------------------------------------------------------------


async def test_classify_returns_result(mocker, sample_email):
    _patch_client(mocker, return_value=_fn_call_response(_VALID_ARGS))
    provider = GeminiProvider()
    result = await provider.classify(sample_email)
    assert isinstance(result, LLMClassificationResult)
    assert result.category == "spam"
    assert result.confidence == 0.95
    assert result.signals == ["promotional language", "suspicious sender domain"]


async def test_classify_no_function_call_raises(mocker, sample_email):
    _patch_client(mocker, return_value=_no_fn_call_response())
    provider = GeminiProvider()
    with pytest.raises(LLMClassificationError, match="no function call"):
        await provider.classify(sample_email)


async def test_classify_empty_candidates_raises(mocker, sample_email):
    _patch_client(mocker, return_value=_empty_candidates_response())
    provider = GeminiProvider()
    with pytest.raises(LLMClassificationError, match="no candidates"):
        await provider.classify(sample_email)


async def test_classify_invalid_category_raises(mocker, sample_email):
    _patch_client(mocker, return_value=_fn_call_response({**_VALID_ARGS, "category": "INVALID"}))
    provider = GeminiProvider()
    with pytest.raises(LLMClassificationError, match="validation"):
        await provider.classify(sample_email)


async def test_classify_confidence_out_of_range_raises(mocker, sample_email):
    _patch_client(mocker, return_value=_fn_call_response({**_VALID_ARGS, "confidence": 1.5}))
    provider = GeminiProvider()
    with pytest.raises(LLMClassificationError, match="validation"):
        await provider.classify(sample_email)


# ---------------------------------------------------------------------------
# Review
# ---------------------------------------------------------------------------


async def test_review_returns_result(mocker, sample_email):
    first = LLMClassificationResult(**{**_VALID_ARGS, "category": "newsletter", "confidence": 0.4})
    mock_client = _patch_client(mocker, return_value=_fn_call_response(_VALID_ARGS))
    provider = GeminiProvider()
    result = await provider.review(sample_email, first)
    assert isinstance(result, LLMClassificationResult)
    assert result.category == "spam"
    mock_client.aio.models.generate_content.assert_called_once()


async def test_review_prompt_includes_first_result(mocker, sample_email):
    first = LLMClassificationResult(**{**_VALID_ARGS, "category": "newsletter", "confidence": 0.4})
    mock_client = _patch_client(mocker, return_value=_fn_call_response(_VALID_ARGS))
    provider = GeminiProvider()
    await provider.review(sample_email, first)
    call_kwargs = mock_client.aio.models.generate_content.call_args.kwargs
    contents = call_kwargs["contents"]
    assert "newsletter" in contents
    assert "0.40" in contents


# ---------------------------------------------------------------------------
# Retry / error handling
# ---------------------------------------------------------------------------


async def test_retries_on_rate_limit(mocker, sample_email):
    mock_client = MagicMock()
    mock_client.aio.models.generate_content = AsyncMock(
        side_effect=[_api_error(429), _fn_call_response(_VALID_ARGS)]
    )
    mocker.patch("app.services.providers.gemini._make_client", return_value=mock_client)
    provider = GeminiProvider()
    result = await provider.classify(sample_email)
    assert isinstance(result, LLMClassificationResult)
    assert mock_client.aio.models.generate_content.call_count == 2


async def test_retries_on_server_error(mocker, sample_email):
    mock_client = MagicMock()
    mock_client.aio.models.generate_content = AsyncMock(
        side_effect=[_api_error(500), _fn_call_response(_VALID_ARGS)]
    )
    mocker.patch("app.services.providers.gemini._make_client", return_value=mock_client)
    provider = GeminiProvider()
    result = await provider.classify(sample_email)
    assert isinstance(result, LLMClassificationResult)
    assert mock_client.aio.models.generate_content.call_count == 2


async def test_retries_on_timeout(mocker, sample_email):
    mock_client = MagicMock()
    mock_client.aio.models.generate_content = AsyncMock(
        side_effect=[TimeoutError(), _fn_call_response(_VALID_ARGS)]
    )
    mocker.patch("app.services.providers.gemini._make_client", return_value=mock_client)
    provider = GeminiProvider()
    result = await provider.classify(sample_email)
    assert isinstance(result, LLMClassificationResult)
    assert mock_client.aio.models.generate_content.call_count == 2


async def test_retries_exhausted_raises(mocker, sample_email):
    # llm_max_retries default = 2 → 3 total attempts
    mock_client = MagicMock()
    mock_client.aio.models.generate_content = AsyncMock(
        side_effect=[_api_error(429), _api_error(429), _api_error(429)]
    )
    mocker.patch("app.services.providers.gemini._make_client", return_value=mock_client)
    provider = GeminiProvider()
    with pytest.raises(LLMClassificationError):
        await provider.classify(sample_email)
    assert mock_client.aio.models.generate_content.call_count == 3


async def test_non_retryable_status_raises_immediately(mocker, sample_email):
    mock_client = MagicMock()
    mock_client.aio.models.generate_content = AsyncMock(side_effect=_api_error(400))
    mocker.patch("app.services.providers.gemini._make_client", return_value=mock_client)
    provider = GeminiProvider()
    with pytest.raises(LLMClassificationError):
        await provider.classify(sample_email)
    assert mock_client.aio.models.generate_content.call_count == 1
