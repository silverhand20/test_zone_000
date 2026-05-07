import asyncio
import logging
import random
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import ValidationError

from app.config import settings
from app.services.eml_parser import ParsedEmail

logger = logging.getLogger(__name__)

_RETRYABLE_CODES = frozenset({429, 500, 502, 503, 504})
_BODY_LIMIT = 4000

_CLASSIFY_TOOL = types.Tool(
    function_declarations=[
        types.FunctionDeclaration(
            name="classify_email",
            description="Classify an email into a predefined category with supporting evidence.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "category": types.Schema(
                        type=types.Type.STRING,
                        enum=[
                            "spam",
                            "phishing",
                            "newsletter",
                            "transactional",
                            "personal",
                            "automated",
                        ],
                        description="The email category.",
                    ),
                    "confidence": types.Schema(
                        type=types.Type.NUMBER,
                        description="Confidence score between 0.0 (lowest) and 1.0 (highest).",
                    ),
                    "reasoning": types.Schema(
                        type=types.Type.STRING,
                        description="Explanation of why this category was chosen.",
                    ),
                    "signals": types.Schema(
                        type=types.Type.ARRAY,
                        items=types.Schema(type=types.Type.STRING),
                        description="Observable signals supporting this classification.",
                    ),
                },
                required=["category", "confidence", "reasoning", "signals"],
            ),
        )
    ]
)

_TOOL_CONFIG = types.ToolConfig(
    function_calling_config=types.FunctionCallingConfig(
        mode="ANY",
        allowed_function_names=["classify_email"],
    )
)

_SYSTEM_INSTRUCTION = (
    "You are an email classification system. "
    "Analyse the provided email and classify it using the classify_email function."
)


def _make_client() -> genai.Client:
    return genai.Client(api_key=settings.gemini_api_key)


class GeminiProvider:
    def __init__(self) -> None:
        self._client = _make_client()

    async def classify(self, parsed_email: ParsedEmail) -> Any:
        content = _build_content(parsed_email)
        return await self._call_with_retry(lambda: self._request(content))

    async def review(self, parsed_email: ParsedEmail, first_result: Any) -> Any:
        content = (
            f"{_build_content(parsed_email)}\n\n"
            f"Previous classification: {first_result.category} "
            f"(confidence: {first_result.confidence:.2f})\n"
            f"Previous reasoning: {first_result.reasoning}\n\n"
            "Confidence was below threshold. Please reconsider and provide "
            "a more decisive classification."
        )
        return await self._call_with_retry(lambda: self._request(content))

    async def _request(self, user_content: str) -> Any:
        from app.services.llm_classifier import LLMClassificationError, LLMClassificationResult

        response = await self._client.aio.models.generate_content(
            model=settings.gemini_model,
            contents=user_content,
            config=types.GenerateContentConfig(
                system_instruction=_SYSTEM_INSTRUCTION,
                tools=[_CLASSIFY_TOOL],
                tool_config=_TOOL_CONFIG,
            ),
        )
        return _extract_result(response, LLMClassificationResult, LLMClassificationError)

    async def _call_with_retry(self, coro_factory) -> Any:
        from app.services.llm_classifier import LLMClassificationError

        last_exc: Exception | None = None
        for attempt in range(settings.llm_max_retries + 1):
            try:
                return await asyncio.wait_for(
                    coro_factory(),
                    timeout=float(settings.llm_timeout_seconds),
                )
            except TimeoutError as exc:
                logger.warning("Gemini API timeout (attempt %d)", attempt + 1)
                last_exc = exc
            except genai_errors.APIError as exc:
                code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
                logger.warning(
                    "Gemini API error %s (attempt %d): %s", code, attempt + 1, exc
                )
                if code not in _RETRYABLE_CODES:
                    raise LLMClassificationError(
                        f"Gemini API non-retryable error (code {code}): {exc}"
                    ) from exc
                last_exc = exc

            if attempt < settings.llm_max_retries:
                delay = (2 ** attempt) + random.uniform(0, 1)
                logger.debug("Retrying in %.2fs (attempt %d)", delay, attempt + 1)
                await asyncio.sleep(delay)

        raise LLMClassificationError(
            f"Gemini API failed after {settings.llm_max_retries + 1} attempt(s)"
        ) from last_exc


def _build_content(parsed_email: ParsedEmail) -> str:
    lines: list[str] = []
    if parsed_email.from_email:
        lines.append(f"From: {parsed_email.from_email}")
    if parsed_email.to_email:
        lines.append(f"To: {parsed_email.to_email}")
    if parsed_email.subject:
        lines.append(f"Subject: {parsed_email.subject}")
    if parsed_email.date:
        lines.append(f"Date: {parsed_email.date}")
    body = parsed_email.text_body or parsed_email.html_body or ""
    if len(body) > _BODY_LIMIT:
        body = body[:_BODY_LIMIT] + "... [truncated]"
    lines.append(f"\nBody:\n{body}")
    return "\n".join(lines)


def _extract_result(response: Any, result_cls: type, error_cls: type) -> Any:
    candidates = getattr(response, "candidates", [])
    if not candidates:
        raise error_cls("Gemini returned no candidates (possible content filtering)")

    parts = getattr(getattr(candidates[0], "content", None), "parts", [])
    for part in parts:
        fc = getattr(part, "function_call", None)
        if fc and getattr(fc, "name", None) == "classify_email":
            try:
                return result_cls.model_validate(dict(fc.args))
            except ValidationError as exc:
                raise error_cls(
                    f"Function call arguments failed validation: {exc}"
                ) from exc

    raise error_cls("Gemini response contained no function call")
