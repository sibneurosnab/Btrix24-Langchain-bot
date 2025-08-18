"""
Модуль для работы с историей диалогов и сессиями в Redis.

Основные функции:
- Сохранение и загрузка истории сообщений
- Управление сессиями пользователей
- Хранение пользовательских названий чатов
- Ограничение размера истории диалогов
"""

import json
import logging
from datetime import datetime, timezone
from typing import Dict, List

import redis.asyncio as redis  # type: ignore
from langchain_core.messages import (  # type: ignore
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
)

from .config import settings

logger = logging.getLogger("memory")

# Инициализация Redis клиента для хранения данных
redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)


def _redis_key(user_id: str, session_id: str) -> str:
    """Генерация ключа Redis для хранения сообщений сессии.

    Args:
        user_id: Идентификатор пользователя
        session_id: Идентификатор сессии

    Returns:
        Ключ Redis в формате session:{user_id}:{session_id}:msgs
    """
    return f"session:{user_id}:{session_id}:msgs"


async def get_history(session_id: str, user_id: str) -> List[Dict[str, str]]:
    """Получение истории чата пользователя для указанной сессии.

    Args:
        session_id: Идентификатор сессии
        user_id: Идентификатор пользователя

    Returns:
        Список сообщений в формате словарей с полями role, message, created_at
    """
    key = _redis_key(user_id, session_id)

    try:
        # Получение списка сообщений из Redis в формате JSON строк
        messages_json = await redis_client.lrange(key, 0, -1)

        # Парсинг JSON и формирование списка словарей
        messages = []
        for msg_json in messages_json:
            try:
                msg = json.loads(msg_json)
                messages.append(msg)
            except json.JSONDecodeError:
                logger.warning(f"Invalid JSON in Redis key {key}: {msg_json}")
                continue

        return messages

    except redis.ConnectionError as e:
        logger.error(f"Redis connection error in get_history: {e}")
        return []
    except Exception as e:
        logger.exception(f"Unexpected error in get_history: {e}")
        return []


async def save_session(
    user_id: str,
    session_id: str,
    user_msg: str,
    assistant_msg: str,
    keep_pairs: int,
) -> None:
    """Сохранение пары сообщений (пользователь-ассистент) в Redis.

    Args:
        user_id: Идентификатор пользователя
        session_id: Идентификатор сессии
        user_msg: Сообщение пользователя
        assistant_msg: Ответ ассистента
        keep_pairs: Максимальное количество пар сообщений для хранения
    """
    key = _redis_key(user_id, session_id)
    now = datetime.now(timezone.utc).isoformat()

    # Формирование сообщений с временной меткой
    user_message = {"role": "user", "message": user_msg, "created_at": now}
    assistant_message = {
        "role": "assistant",
        "message": assistant_msg,
        "created_at": now,
    }

    try:
        # Добавление новых сообщений в конец списка в Redis
        await redis_client.rpush(
            key,
            json.dumps(user_message, ensure_ascii=False),
            json.dumps(assistant_message, ensure_ascii=False),
        )

        # Ограничение количества хранимых пар сообщений
        max_messages = keep_pairs * 2
        current_length = await redis_client.llen(key)

        if current_length > max_messages:
            # Удаление старых сообщений из начала списка
            remove_count = current_length - max_messages
            for _ in range(remove_count):
                await redis_client.lpop(key)

        # Установка времени жизни ключа (7 дней)
        await redis_client.expire(key, 7 * 24 * 3600)

        logger.debug(f"History saved for session {session_id} in Redis")

        # Регистрация сессии в отсортированном наборе с текущей временной меткой
        await register_session(
            user_id, session_id, datetime.now(timezone.utc).timestamp()
        )

    except redis.ConnectionError as e:
        logger.error(f"Redis connection error in save_session: {e}")
        raise
    except Exception as e:
        logger.exception(f"Unexpected error in save_session: {e}")
        raise


async def delete_session(user_id: str, session_id: str) -> None:
    """Удаление истории сообщений и связанных данных сессии.

    Args:
        user_id: Идентификатор пользователя
        session_id: Идентификатор сессии
    """
    key = _redis_key(user_id, session_id)
    try:
        await redis_client.delete(key)
        logger.debug(f"History deleted for session {session_id} in Redis")
        # Удаление сессии из отсортированного набора
        try:
            await redis_client.zrem(_sessions_key(user_id), session_id)
            # Удаление сохранённого названия чата
            try:
                await delete_session_name(user_id, session_id)
            except Exception:
                pass
        except Exception as exc:  # pragma: no cover
            logger.warning("Failed to remove session %s from set: %s", session_id, exc)
    except redis.ConnectionError as e:
        logger.error(f"Redis connection error in delete_session: {e}")
        raise
    except Exception as e:
        logger.exception(f"Unexpected error in delete_session: {e}")
        raise


# ────────────────────────────────────────────────────────────────────────────────
# Вспомогательные функции для преобразования записей Redis в сообщения
# ────────────────────────────────────────────────────────────────────────────────


def _record_to_message(rec: Dict[str, str]) -> BaseMessage | None:  # type: ignore[type-arg]
    """Преобразование записи из Redis в объект сообщения LangChain.

    Args:
        rec: Словарь с полями role, message, created_at

    Returns:
        Обект BaseMessage или None при отсутствии содержимого
    """
    role: str = rec.get("role", "")
    content = rec.get("message", "")
    if not content:
        return None

    # Определение типа сообщения на основе роли
    mapping = {
        "user": HumanMessage,
        "assistant": AIMessage,
        "system": SystemMessage,
    }
    cls = mapping.get(role)
    return cls(content=content) if cls else None


async def get_history_messages(session_id: str, user_id: str) -> list[BaseMessage]:
    """Получение истории сообщений в формате LangChain для шаблона промпта.

    Args:
        session_id: Идентификатор сессии
        user_id: Идентификатор пользователя

    Returns:
        Список объектов BaseMessage для использования в ChatPromptTemplate
    """
    raw = await get_history(session_id, user_id)
    messages: list[BaseMessage] = []
    for rec in raw:
        msg = _record_to_message(rec)
        if msg:
            messages.append(msg)
    return messages


# ────────────────────────────────────────────────────────────────────────────────
# Вспомогательные функции для работы со списком сессий пользователя
# ────────────────────────────────────────────────────────────────────────────────


def _sessions_key(user_id: str) -> str:
    """Генерация ключа для отсортированного набора сессий пользователя.

    Args:
        user_id: Идентификатор пользователя

    Returns:
        Ключ Redis в формате sessions:{user_id}
    """
    return f"sessions:{user_id}"


async def register_session(user_id: str, session_id: str, score_ts: float) -> None:
    """Регистрация или обновление сессии в отсортированном наборе.

    Args:
        user_id: Идентификатор пользователя
        session_id: Идентификатор сессии
        score_ts: Временная метка для сортировки
    """
    try:
        await redis_client.zadd(_sessions_key(user_id), {session_id: score_ts})
    except Exception as exc:  # pragma: no cover
        logger.warning(
            "Failed to register session %s for user %s: %s", session_id, user_id, exc
        )


async def list_sessions(user_id: str) -> list[dict]:
    """Получение списка сессий пользователя, отсортированного по времени активности.

    Args:
        user_id: Идентификатор пользователя

    Returns:
        Список словарей с информацией о сессиях (session_id, last_active, name)
    """
    try:
        key = _sessions_key(user_id)
        # Получение всех session_id и их временных меток в порядке убывания
        sessions = await redis_client.zrevrange(key, 0, -1, withscores=True)
        result: list[dict] = []
        # Загрузка всех пользовательских названий чатов одним запросом
        names_map = await get_all_session_names(user_id)
        if sessions:
            for sid, ts in sessions:
                try:
                    ts_float = float(ts)
                except (TypeError, ValueError):
                    ts_float = 0.0
                result.append(
                    {
                        "session_id": sid,
                        "last_active": datetime.fromtimestamp(
                            ts_float, tz=timezone.utc
                        ).isoformat(),
                        "name": names_map.get(sid),
                    }
                )
            return result

        # Резервный вариант: сканирование ключей, если ZSET ещё не сформирован
        pattern = f"session:{user_id}:*:msgs"
        keys = await redis_client.keys(pattern)
        for key in keys:
            parts = key.split(":")
            if len(parts) >= 3:
                sid = parts[2]
                # Определение времени последней активности по idletime (секунды простоя)
                idle_sec = await redis_client.object("idletime", key) or 0
                try:
                    idle_sec_f = float(idle_sec)
                except (TypeError, ValueError):
                    idle_sec_f = 0.0
                # Переводим в абсолютное время: now - idle
                now_ts = datetime.now(timezone.utc).timestamp()
                ts_float = max(0.0, now_ts - idle_sec_f)
                result.append(
                    {
                        "session_id": sid,
                        "last_active": datetime.fromtimestamp(
                            ts_float, tz=timezone.utc
                        ).isoformat(),
                        "name": names_map.get(sid),
                    }
                )
        # Ручная сортировка результатов
        result.sort(key=lambda x: x["last_active"], reverse=True)
        return result
    except redis.ConnectionError as e:  # pragma: no cover
        logger.error("Redis connection error in list_sessions: %s", e)
        return []
    except Exception as e:  # pragma: no cover
        logger.exception("Unexpected error in list_sessions: %s", e)
        return []


# ────────────────────────────────────────────────────────────────────────────────
# Вспомогательные функции для работы с названиями сессий
# ────────────────────────────────────────────────────────────────────────────────


def _session_names_key(user_id: str) -> str:
    """Генерация ключа для хранения названий сессий.

    Args:
        user_id: Идентификатор пользователя

    Returns:
        Ключ Redis в формате session_names:{user_id}
    """
    return f"session_names:{user_id}"


async def set_session_name(user_id: str, session_id: str, name: str) -> None:
    """Сохранение пользовательского названия для чата.

    Args:
        user_id: Идентификатор пользователя
        session_id: Идентификатор сессии
        name: Название чата
    """
    try:
        await redis_client.hset(_session_names_key(user_id), session_id, name)
    except Exception as exc:  # pragma: no cover
        logger.warning(
            "Failed to set session name %s for user %s: %s", session_id, user_id, exc
        )


async def get_session_name(user_id: str, session_id: str) -> str | None:  # type: ignore[override]
    """Получение названия чата или None, если название не задано.

    Args:
        user_id: Идентификатор пользователя
        session_id: Идентификатор сессии

    Returns:
        Название чата или None
    """
    try:
        return await redis_client.hget(_session_names_key(user_id), session_id)
    except Exception:
        return None


async def delete_session_name(user_id: str, session_id: str) -> None:
    """Удаление названия чата при удалении сессии.

    Args:
        user_id: Идентификатор пользователя
        session_id: Идентификатор сессии
    """
    try:
        await redis_client.hdel(_session_names_key(user_id), session_id)
    except Exception:
        pass


async def get_all_session_names(user_id: str) -> dict[str, str]:
    """Получение всех названий чатов пользователя.

    Args:
        user_id: Идентификатор пользователя

    Returns:
        Словарь {session_id: name} с названиями чатов
    """
    try:
        names = await redis_client.hgetall(_session_names_key(user_id))
        return names or {}
    except Exception:
        return {}
