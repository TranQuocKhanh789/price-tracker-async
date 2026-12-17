from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    app_name: str = "PriceTrackerAPI"
    database_url: str = (
        "postgresql+psycopg://tracker_user:tracker_pass@localhost:5432/price_tracker"
    )
    redis_url: str = "redis://localhost:6379/0"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


    telegram_bot_token: str | None = None
    telegram_default_chat_id: str | None = None
settings = Settings()
