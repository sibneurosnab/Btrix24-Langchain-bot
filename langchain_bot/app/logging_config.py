"""
Централизованная конфигурация логгирования для LangChain Bot.

Предоставляет структурированное логирование с поддержкой:
- Correlation ID для отслеживания запросов
- JSON-форматирование для продакшена
- Измерение производительности операций
- Фильтрация избыточных логов от сторонних библиотек
"""

import json
import logging
import time
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any, Optional

from .config import settings

# Контекстная переменная для отслеживания запросов (correlation ID)
correlation_id: ContextVar[str] = ContextVar("correlation_id", default="")


class CorrelationFilter(logging.Filter):
    """Фильтр для добавления correlation_id в каждую запись лога."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = correlation_id.get() or "unknown"
        return True


class StructuredFormatter(logging.Formatter):
    """JSON-форматтер для структурированного логирования в продакшене."""

    def formatTime(
        self, record: logging.LogRecord, datefmt: Optional[str] = None
    ) -> str:  # noqa: N802
        # ISO-8601 (UTC) с миллисекундами и Z-суффиксом
        dt = datetime.fromtimestamp(record.created, tz=timezone.utc)
        # Python 3.11: timespec="milliseconds" поддерживается
        try:
            iso = dt.isoformat(timespec="milliseconds")
        except TypeError:
            # fallback: вручную обрезаем до миллисекунд
            iso = dt.isoformat()
            if "." in iso:
                head, tail = iso.split(".", 1)
                ms = tail.split("+", 1)[0].split("Z", 1)[0][:3]
                iso = f"{head}.{ms}"
        # приведение "+00:00" → "Z"
        return iso.replace("+00:00", "Z").rstrip("Z") + "Z"

    def format(self, record: logging.LogRecord) -> str:
        # Основные поля для каждой записи лога
        log_data: dict[str, Any] = {
            "ts": self.formatTime(record),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Добавляем correlation_id только если он задан и не равен "unknown"
        corr_id = getattr(record, "correlation_id", "")
        if corr_id and corr_id != "unknown":
            log_data["correlation_id"] = corr_id

        # Переносим известные дополнительные поля из record в JSON
        extra_fields = [
            "request_id",
            "session_id",
            "duration_ms",
            "operation",
            "message_length",
            "stream_tokens",
            "final_messages_count",
            "input_tokens",
            "output_tokens",
            "total_tokens",
            "count_method",
            "step_index",
            "steps",
            "tools_used",
            "model_name",
            "error",
            "tool_errors",
            "llm_timeouts",
            "tool_timeouts",
            "retries",
            "tool",
            "success",
            # Дополнительные поля, используемые для датасета запросов
            "prompt",
        ]

        for key in extra_fields:
            if hasattr(record, key):
                log_data[key] = getattr(record, key)

        # Добавляем информацию об исключении при наличии
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_data, ensure_ascii=False)


def setup_logging() -> None:
    """Настраивает логгирование для всего приложения.

    Устанавливает уровень логирования, форматтер и фильтры.
    Подавляет избыточные логи от сторонних библиотек.
    """
    level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)

    # Удаляем существующие обработчики для чистой конфигурации
    root_logger = logging.getLogger()
    root_logger.handlers.clear()

    # Создаём обработчик для вывода логов
    handler = logging.StreamHandler()

    # Выбираем форматтер в зависимости от настроек
    if settings.LOG_FORMAT == "structured":
        formatter = StructuredFormatter()
    else:
        formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s [%(correlation_id)s]: %(message)s"
        )

    handler.setFormatter(formatter)

    # Добавляем фильтр для отслеживания запросов
    correlation_filter = CorrelationFilter()
    handler.addFilter(correlation_filter)

    # Настраиваем корневой логгер с выбранными параметрами
    root_logger.addHandler(handler)
    root_logger.setLevel(level)

    # Подавляем избыточные логи от сторонних библиотек
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Возвращает настроенный логгер для указанного модуля."""
    return logging.getLogger(name)


def set_correlation_id(corr_id: Optional[str] = None) -> str:
    """Устанавливает correlation_id для текущего контекста запроса.

    Args:
        corr_id: Идентификатор запроса. Если не указан, генерируется UUID.

    Returns:
        Установленный correlation_id.
    """
    if corr_id is None:
        corr_id = str(uuid.uuid4())[:8]
    correlation_id.set(corr_id)
    return corr_id


def get_correlation_id() -> str:
    """Возвращает текущий correlation_id из контекста (или пустую строку)."""
    try:
        return correlation_id.get() or ""
    except Exception:
        return ""


def log_operation_metrics(
    logger: logging.Logger, operation: str, duration_ms: float, **kwargs: Any
) -> None:
    """Логгирует метрики выполнения операции.

    Args:
        logger: Логгер для записи метрик
        operation: Название операции
        duration_ms: Длительность выполнения в миллисекундах
        **kwargs: Дополнительные метаданные операции
    """
    logger.info(
        f"Operation completed: {operation}",
        extra={"operation": operation, "duration_ms": round(duration_ms, 2), **kwargs},
    )


class PerformanceContext:
    """Контекстный менеджер для измерения производительности операций.

    Автоматически логирует начало, завершение или ошибку операции
    с указанием времени выполнения.
    """

    def __init__(self, logger: logging.Logger, operation: str, **metadata: Any):
        self.logger = logger
        self.operation = operation
        self.metadata = metadata
        self.start_time: float = 0

    def __enter__(self) -> "PerformanceContext":
        self.start_time = time.time()
        self.logger.debug(
            f"Starting operation: {self.operation}", extra={"operation": self.operation}
        )
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        duration_ms = (time.time() - self.start_time) * 1000

        if exc_type is None:
            log_operation_metrics(
                self.logger, self.operation, duration_ms, **self.metadata
            )
        else:
            self.logger.error(
                f"Operation failed: {self.operation}",
                extra={
                    "operation": self.operation,
                    "duration_ms": round(duration_ms, 2),
                    "error": str(exc_val),
                    **self.metadata,
                },
            )
