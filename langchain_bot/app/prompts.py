"""
Модуль для работы с промптами LangChain.

Предоставляет:
- Шаблоны ChatPromptTemplate для LangGraph агента
- Функции для загрузки промптов из файлов
- Динамическое обновление промптов без перезапуска приложения
- Различные типы промптов (системный, аналитический, глобальный и др.)
"""

from __future__ import annotations

from pathlib import Path

from langchain_core.prompts import (  # type: ignore
    ChatPromptTemplate,
    MessagesPlaceholder,
)

from .config import settings

# ─── Системный промпт ──────────────────────────────────────────────────────────
# Основной промпт, определяющий поведение и возможности ассистента
SYSTEM_PROMPT = settings.SYSTEM_PROMPT

# ─── Аналитический промпт (дополнительный контекст) ─────────────────────────────
# Предоставляет дополнительный контекст для анализа сделок и лидов.
# Может подгружаться из конфигурации, БД или файла. По умолчанию пустой.

# Путь к файлу аналитического промпта (можно редактировать без перезапуска)
_ANALYTICS_PATH = Path(__file__).parent / "analytics_prompt.txt"


def load_analytics_prompt() -> str:
    """Загрузка аналитического промпта из файла.
    
    Returns:
        Содержимое файла analytics_prompt.txt или пустая строка при отсутствии файла
    """
    try:
        return _ANALYTICS_PATH.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


ANALYTICS_PROMPT_DEFAULT = load_analytics_prompt()


# ─── Шаблон промпта чата ────────────────────────────────────────────────────────
# Последовательность сообщений: System → История → User Input.
# Дополнительные промпты добавляются в функции agent модуля graph.py
prompt_template = ChatPromptTemplate.from_messages(
    [
        ("system", SYSTEM_PROMPT),
        MessagesPlaceholder("history"),
        ("human", "{input}"),
    ]
)

# Путь к файлу глобального промпта (можно редактировать без перезапуска)
_GLOBAL_PATH = Path(__file__).parent / "global_prompt.txt"


def load_global_prompt() -> str:
    """Загрузка глобального промпта из файла.
    
    Returns:
        Содержимое файла global_prompt.txt или пустая строка при отсутствии файла
    """
    try:
        return _GLOBAL_PATH.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


GLOBAL_PROMPT_DEFAULT = load_global_prompt()

# Путь к файлу базового промпта
_BASIC_PATH = Path(__file__).parent / "basic_prompt.txt"


def load_basic_prompt() -> str:
    """Загрузка базового промпта из файла.
    
    Returns:
        Содержимое файла basic_prompt.txt или пустая строка при отсутствии файла
    """
    try:
        return _BASIC_PATH.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


BASIC_PROMPT_DEFAULT = load_basic_prompt()

# Путь к файлу продуктового промпта
_PRODUCT_PATH = Path(__file__).parent / "product_prompt.txt"


def load_product_prompt() -> str:
    """Загрузка продуктового промпта из файла.
    
    Returns:
        Содержимое файла product_prompt.txt или пустая строка при отсутствии файла
    """
    try:
        return _PRODUCT_PATH.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


PRODUCT_PROMPT_DEFAULT = load_product_prompt()

# Путь к файлу промпта карты стадий
_STAGE_MAP_PATH = Path(__file__).parent / "stage_map.txt"


def load_stage_map_prompt() -> str:
    """Загрузка промпта карты стадий из файла.
    
    Returns:
        Содержимое файла stage_map.txt или пустая строка при отсутствии файла
    """
    try:
        return _STAGE_MAP_PATH.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


STAGE_MAP_PROMPT_DEFAULT = load_stage_map_prompt()

__all__ = [
    "prompt_template",
    "SYSTEM_PROMPT",
    "ANALYTICS_PROMPT_DEFAULT",
    "load_analytics_prompt",
    "GLOBAL_PROMPT_DEFAULT",
    "load_global_prompt",
    "BASIC_PROMPT_DEFAULT",
    "load_basic_prompt",
    "PRODUCT_PROMPT_DEFAULT",
    "load_product_prompt",
    "STAGE_MAP_PROMPT_DEFAULT",
    "load_stage_map_prompt",
]
