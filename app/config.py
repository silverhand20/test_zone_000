from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    max_upload_size_mb: int = 10

    llm_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    llm_concurrency_limit: int = 5
    llm_timeout_seconds: int = 30
    llm_max_retries: int = 2
    low_confidence_threshold: float = 0.75

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
