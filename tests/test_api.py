import asyncio
import uuid

import pytest
from httpx import AsyncClient

from app.services.llm_classifier import LLMClassificationError, LLMClassificationResult

_GOOD_EML = (
    b"MIME-Version: 1.0\r\n"
    b"From: alice@example.com\r\n"
    b"To: bob@example.com\r\n"
    b"Subject: Test\r\n"
    b"Date: Tue, 06 May 2026 12:00:00 +0000\r\n"
    b"\r\n"
    b"Hello world."
)


def _post_eml(client: AsyncClient, raw_bytes: bytes):
    return client.post(
        "/classify/",
        files={"file": ("test.eml", raw_bytes, "message/rfc822")},
    )


async def test_post_valid_eml_returns_201(client, patched_llm):
    response = await _post_eml(client, _GOOD_EML)
    assert response.status_code == 201


async def test_post_duplicate_eml_returns_200(client, patched_llm):
    await _post_eml(client, _GOOD_EML)
    response = await _post_eml(client, _GOOD_EML)
    assert response.status_code == 200


async def test_duplicate_returns_same_id(client, patched_llm):
    first = await _post_eml(client, _GOOD_EML)
    second = await _post_eml(client, _GOOD_EML)
    assert first.json()["id"] == second.json()["id"]


async def test_duplicate_does_not_call_llm_twice(client, patched_llm):
    await _post_eml(client, _GOOD_EML)
    await _post_eml(client, _GOOD_EML)
    assert patched_llm.call_count == 1


async def test_concurrent_duplicates_call_llm_once(client, patched_llm):
    responses = await asyncio.gather(*[_post_eml(client, _GOOD_EML) for _ in range(5)])
    ids = {r.json()["id"] for r in responses}
    assert len(ids) == 1
    assert patched_llm.call_count == 1


async def test_invalid_eml_returns_422(client):
    response = await _post_eml(client, b"not a valid email\x00\x01")
    assert response.status_code == 422


async def test_get_existing_record_returns_200(client, patched_llm):
    post_resp = await _post_eml(client, _GOOD_EML)
    record_id = post_resp.json()["id"]
    get_resp = await client.get(f"/classify/{record_id}/")
    assert get_resp.status_code == 200


async def test_get_unknown_id_returns_404(client):
    get_resp = await client.get(f"/classify/{uuid.uuid4()}/")
    assert get_resp.status_code == 404


async def test_llm_failure_returns_503(client, mocker):
    mocker.patch(
        "app.services.classification_service.classify_email",
        side_effect=LLMClassificationError("timeout"),
    )
    response = await _post_eml(client, _GOOD_EML)
    assert response.status_code == 503
    assert response.headers["retry-after"] == "30"
    body = response.json()["detail"]
    assert body["status"] == "failed"
    assert "record_id" in body


async def test_llm_failure_record_id_is_valid_uuid(client, mocker):
    import uuid as _uuid

    mocker.patch(
        "app.services.classification_service.classify_email",
        side_effect=LLMClassificationError("timeout"),
    )
    response = await _post_eml(client, _GOOD_EML)
    record_id = response.json()["detail"]["record_id"]
    _uuid.UUID(record_id)  # raises if not a valid UUID


async def test_duplicate_failed_invalid_returns_422(client):
    bad_eml = b"not a valid email\x00\x01"
    first = await _post_eml(client, bad_eml)
    assert first.status_code == 422
    second = await _post_eml(client, bad_eml)
    assert second.status_code == 422


async def test_low_confidence_triggers_review_and_reviewed_true(client, mocker):
    mocker.patch(
        "app.services.classification_service.classify_email",
        return_value=LLMClassificationResult(
            category="spam",
            confidence=0.4,
            reasoning="unsure",
            signals=[],
        ),
    )
    mocker.patch(
        "app.services.classification_service.review_low_confidence",
        return_value=LLMClassificationResult(
            category="spam",
            confidence=0.9,
            reasoning="definitely spam",
            signals=["suspicious link"],
        ),
    )
    response = await _post_eml(client, _GOOD_EML)
    assert response.json()["reviewed"] is True
