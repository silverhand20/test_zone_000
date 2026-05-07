import asyncio
from typing import Literal

from pydantic import BaseModel, Field

from app.config import settings
from app.services.eml_parser import ParsedEmail

_CategoryLiteral = Literal[
    "spam", "phishing", "newsletter", "transactional", "personal", "automated"
]

# Limits concurrent in-flight LLM requests across the entire process.
_semaphore = asyncio.Semaphore(settings.llm_concurrency_limit)


class LLMClassificationResult(BaseModel):
    category: _CategoryLiteral
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str
    signals: list[str]


class LLMClassificationError(Exception):
    pass


def _get_provider():
    if settings.llm_provider == "gemini":
        if not settings.gemini_api_key:
            raise LLMClassificationError(
                "GEMINI_API_KEY is not set. Add it to your .env file."
            )
        from app.services.providers.gemini import GeminiProvider
        return GeminiProvider()
    raise LLMClassificationError(
        f"Unknown LLM provider: {settings.llm_provider!r}. Supported: 'gemini'."
    )


async def classify_email(parsed_email: ParsedEmail) -> LLMClassificationResult:
    async with _semaphore:
        return await _get_provider().classify(parsed_email)


async def review_low_confidence(
    parsed_email: ParsedEmail,
    first_result: LLMClassificationResult,
) -> LLMClassificationResult:
    async with _semaphore:
        return await _get_provider().review(parsed_email, first_result)
