import uuid

from pydantic import BaseModel, ConfigDict, Field


class ClassificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    category: str | None = None
    confidence: float | None = None
    reasoning: str | None = None
    signals: list[str] = Field(default_factory=list)
    reviewed: bool
