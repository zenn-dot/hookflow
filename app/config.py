from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App configuration. Values come from environment variables or a .env file."""

    database_url: str = "postgresql+psycopg2://hookflow:hookflow@localhost:5432/hookflow"

    # Total attempts allowed per delivery (the first send counts as attempt 1).
    max_delivery_attempts: int = 5
    # How long to wait for the receiving server before giving up.
    delivery_timeout_seconds: float = 5.0
    # Response bodies are truncated to this many characters before saving.
    response_body_max_chars: int = 1000

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
