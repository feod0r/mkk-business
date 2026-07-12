from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    database_url: str = "postgresql+asyncpg://payments:payments@localhost:5432/payments"
    api_key: str = "dev-api-key-change-me"


settings = Settings()
