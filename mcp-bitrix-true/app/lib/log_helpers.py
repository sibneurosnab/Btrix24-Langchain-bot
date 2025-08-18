"""
Утилиты для безопасного логирования.
"""

import re
from typing import Any, Union  # noqa: F401


def sanitize_for_logging(
    data: Union[dict[str, Any], Any],
) -> Union[dict[str, Any], Any]:
    """
    Маскирует чувствительные данные в словаре для безопасного логирования.

    Args:
        data: Словарь или любое другое значение для логирования

    Returns:
        Очищенная копия данных с замаскированными токенами и паролями
    """
    if not isinstance(data, dict):
        return data

    # Ключи, которые нужно маскировать (регистронезависимо)
    sensitive_keys = {
        "auth",
        "token",
        "access_token",
        "refresh_token",
        "authorization",
        "password",
        "secret",
        "key",
        "client_secret",
        "api_key",
        "bearer",
    }

    sanitized: dict[str, Any] = {}
    for key, value in data.items():
        key_lower = key.lower()

        # Проверяем, содержит ли ключ чувствительные слова
        if any(sensitive_word in key_lower for sensitive_word in sensitive_keys):
            sanitized[key] = "***MASKED***"
        elif isinstance(value, dict):
            # Рекурсивно обрабатываем вложенные словари
            sanitized[key] = sanitize_for_logging(value)
        elif isinstance(value, list):
            # Обрабатываем списки
            sanitized[key] = [sanitize_for_logging(item) for item in value]
        else:
            sanitized[key] = value

    return sanitized


def mask_url_tokens(url: str) -> str:
    """
    Маскирует токены в URL для безопасного логирования.

    Args:
        url: URL, который может содержать токены

    Returns:
        URL с замаскированными токенами
    """
    # Маскируем параметры, которые могут содержать токены
    patterns = [
        (
            r"([?&])(auth|token|access_token|refresh_token|authorization)=([^&]+)",
            r"\1\2=***MASKED***",
        ),
        (r"(Bearer\s+)([^\s]+)", r"\1***MASKED***"),
        (r"(/rest/)([^/]+)(/[^/]+)", r"\1***MASKED***\3"),  # Bitrix webhook URLs
    ]

    masked_url = url
    for pattern, replacement in patterns:
        masked_url = re.sub(pattern, replacement, masked_url, flags=re.IGNORECASE)

    return masked_url
