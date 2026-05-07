from fastapi import FastAPI

from app.api.classify import router as classify_router

app = FastAPI(
    title="Email Classifier",
    version="0.1.0",
    description=(
        "REST API that accepts `.eml` files, classifies them with Gemini "
        "using function calling, and deduplicates by SHA-256 content hash so "
        "the same file is never sent to the LLM twice.\n\n"
        "**Swagger UI**: `/docs`  |  **ReDoc**: `/redoc`"
    ),
    openapi_tags=[
        {
            "name": "classify",
            "description": "Submit `.eml` files for classification and retrieve results.",
        }
    ],
)
app.include_router(classify_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
