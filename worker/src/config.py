from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    database_url: str = "postgresql+asyncpg://payments:payments@localhost:5432/payments"
    rabbitmq_url: str = "amqp://payments:payments@localhost:5672/"

    # Emulated gateway (see src/services/gateway.py)
    gateway_min_delay_seconds: float = 2.0
    gateway_max_delay_seconds: float = 5.0
    gateway_success_rate: float = 0.9

    # Consumer retry/backoff for the payments.new queue (see src/topology.py)
    max_delivery_attempts: int = 3
    retry_base_delay_seconds: float = 2.0

    webhook_timeout_seconds: float = 5.0

    outbox_poll_interval_seconds: float = 1.0
    outbox_batch_size: int = 20


settings = Settings()
