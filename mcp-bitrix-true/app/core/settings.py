from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Единые настройки приложения, читаемые из переменных окружения или .env файла."""

    # ─────────── Bitrix ───────────
    BITRIX_WEBHOOK_URL: str | None = Field(default=None)
    BITRIX_DOMAIN: str | None = Field(default=None)
    BITRIX_CLIENT_ID: str | None = Field(default=None)
    BITRIX_CLIENT_SECRET: str | None = Field(default=None)
    BITRIX_REFRESH_TOKEN: str | None = Field(default=None)

    BITRIX_API_PAGE_SIZE: int = Field(default=50)

    # ─────────── Whisper / OpenAI ───────────
    WHISPER_URL: str = Field(default="http://whisper-asr:9000/asr?output=txt")
    OPENAI_API_KEY: str | None = Field(default=None)
    OPENAI_WHISPER_MODEL: str = Field(default="whisper-1")

    # ─────────── Параллелизм и лимиты ───────────
    MAX_PARALLEL_CALLS: int = Field(default=3)
    # Минимальный интервал между запросами к OpenAI (секунды) — защищает от лимита 20 req/min
    OPENAI_REQUEST_MIN_INTERVAL_SEC: float = Field(default=3.1)

    # ─────────── Логгирование ───────────
    LOG_LEVEL: str = Field(default="INFO")
    LOG_FORMAT: str = Field(default="structured")  # "simple" или "structured"

    # Pydantic-Settings использует model_config
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


@lru_cache()
def get_settings() -> Settings:
    """Cached accessor, чтобы не парсить env многократно."""
    return Settings()


# Создаём singleton-экземпляр, которым можно пользоваться напрямую
settings = get_settings()
