"""Централизованная конфигурация логгирования для MCP Server."""

import json
import logging
import time
import uuid
from contextvars import ContextVar
from typing import Any, Optional

from app.core.settings import settings

# Контекстная переменная для correlation ID
correlation_id: ContextVar[str] = ContextVar("correlation_id", default="")


class CorrelationFilter(logging.Filter):
    """Добавляет correlation_id в каждую запись лога."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = correlation_id.get() or "unknown"
        return True


class StructuredFormatter(logging.Formatter):
    """JSON-форматтер для структурированного логгирования."""

    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "timestamp": self.formatTime(record),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "correlation_id": getattr(record, "correlation_id", "unknown"),
        }

        # Добавляем дополнительные поля если есть
        if hasattr(record, "deal_id"):
            log_data["deal_id"] = getattr(record, "deal_id")
        if hasattr(record, "lead_id"):
            log_data["lead_id"] = getattr(record, "lead_id")
        if hasattr(record, "duration_ms"):
            log_data["duration_ms"] = getattr(record, "duration_ms")
        if hasattr(record, "operation"):
            log_data["operation"] = getattr(record, "operation")
        if hasattr(record, "function"):
            log_data["function"] = getattr(record, "function")

        # Добавляем traceback при ошибках
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_data, ensure_ascii=False)


def setup_logging() -> None:
    """Настраивает логгирование для всего приложения."""
    level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)

    # Очищаем существующие обработчики
    root_logger = logging.getLogger()
    root_logger.handlers.clear()

    # Создаем обработчик
    handler = logging.StreamHandler()

    # Выбираем форматтер
    if settings.LOG_FORMAT == "structured":
        formatter = StructuredFormatter()
    else:
        formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s [%(correlation_id)s]: %(message)s"
        )

    handler.setFormatter(formatter)

    # Добавляем фильтр для correlation_id
    correlation_filter = CorrelationFilter()
    handler.addFilter(correlation_filter)

    # Настраиваем корневой логгер
    root_logger.addHandler(handler)
    root_logger.setLevel(level)

    # Подавляем избыточные логи
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Возвращает логгер с настроенными фильтрами."""
    return logging.getLogger(name)


def set_correlation_id(corr_id: Optional[str] = None) -> str:
    """Устанавливает correlation_id для текущего контекста."""
    if corr_id is None:
        corr_id = str(uuid.uuid4())[:8]
    correlation_id.set(corr_id)
    return corr_id


def log_operation_metrics(
    logger: logging.Logger, operation: str, duration_ms: float, **kwargs: Any
) -> None:
    """Логгирует метрики операции."""
    logger.info(
        f"Operation completed: {operation}",
        extra={"operation": operation, "duration_ms": round(duration_ms, 2), **kwargs},
    )


class PerformanceContext:
    """Контекстный менеджер для измерения производительности."""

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
