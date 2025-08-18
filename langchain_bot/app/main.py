"""
Точка входа FastAPI для LangChain‑бота.

Основные компоненты:
- FastAPI приложение с эндпоинтами для чата, конфигурации и управления
- Middleware для отслеживания запросов (correlation ID)
- Обработка аутентификации и авторизации
- Управление сессиями и историей диалогов
- Динамическое обновление конфигурации без перезапуска
"""

from __future__ import annotations

import json
import pathlib
import tempfile
import time

# Импорт для работы с временными метками при регистрации сессии
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import bcrypt
import redis.asyncio as redis
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware

# Импорт для работы с MCP клиентом и health-check
from pydantic import BaseModel, Field
from sse_starlette import EventSourceResponse

from . import memory, prompts
from .auth import AdminAccess, ChatAccess, DirectorAccess, create_jwt_token
from .config import RUNTIME_CFG, settings
from .graph import get_mcp_client, init_tools_and_llm, run_graph  # ← импортируем сразу
from .logging_config import (
    PerformanceContext,
    get_correlation_id,
    get_logger,
    set_correlation_id,
    setup_logging,
)
from .models.common import Role

# Инициализация системы логирования
setup_logging()
logger = get_logger("main")

# Инициализация Redis для хранения данных пользователей
user_redis = redis.from_url(settings.REDIS_URL, decode_responses=True)

app = FastAPI(title=settings.API_TITLE, version=settings.API_VERSION)


@app.on_event("startup")
async def startup_event():
    """
    Действия при запуске приложения:
    1) Проверка доступности MCP-сервера через общий клиент.
    2) Инициализация инструментов и LLM.
    3) Предзагрузка кодировщика tiktoken для оптимизации первого запроса.
    """
    logger.info("Performing startup health check of MCP server via shared MCP client…")

    try:
        # Используем общий MCP клиент вместо создания отдельного
        client = await get_mcp_client()
        tools = await client.get_tools()
        logger.info("MCP health check OK: %d tools reported by server.", len(tools))
    except Exception as exc:  # pragma: no cover
        # не критично: продолжим запуск, но сообщим в лог
        logger.warning("MCP health check failed (non‑blocking): %s", exc)

    # ── Инициализация LLM и инструментов ───────────────────────────────────────────
    logger.info("Initializing MCP tools and LLM…")
    try:
        await init_tools_and_llm()
    except Exception as exc:
        logger.error("Failed to initialize tools and LLM: %s", exc)
        raise

    # ── Предзагрузка кодировщика tiktoken ──────────────────────────────────────────
    # Первая генерация токенов вызывает tiktoken.encoding_for_model(),
    # которая при отсутствии локального кеша скачивает файл кодировки (~3-4 МБ)
    # с openaipublic.blob.core.windows.net, что вызывает задержку 10-20 сек.
    # Чтобы не блокировать первый запрос пользователя, выполняем загрузку
    # кодировки на этапе старта приложения.
    try:
        from .graph import _get_encoding  # локальная util-функция

        _get_encoding(settings.OPENAI_MODEL)
        logger.info("tiktoken encoding for model %s pre-loaded", settings.OPENAI_MODEL)
    except Exception as exc:  # pragma: no cover
        # Не критично: если не получилось — работаем как есть
        logger.warning("Failed to pre-load tiktoken encoding: %s", exc)


# ── Завершение работы: освобождение ресурсов ─────────────────────────────────────────


@app.on_event("shutdown")
async def shutdown_event():
    """Корректное закрытие ресурсов при остановке приложения.

    Best practice (июль-2025):
      • Закрытие ChatOpenAI через ``aclose`` для завершения HTTP-пула;
      • Закрытие `MultiServerMCPClient` (aclose) для завершения соединений;
      • Закрытие Redis-клиентов для освобождения TCP-сокетов.
    """

    # 1. Закрытие LLM_BASE и MCP-клиента
    try:
        from . import graph as _graph  # локальный импорт, чтобы не создавать циклы

        if _graph.LLM_BASE is not None:
            try:
                await _graph.LLM_BASE.aclose()  # type: ignore[attr-defined]
                logger.info("LLM_BASE closed successfully during shutdown")
            except AttributeError:
                pass  # Метод может отсутствовать в mock-объектах при тестах

        if getattr(_graph, "_mcp_client", None) is not None:
            client = _graph._mcp_client  # type: ignore[attr-defined]
            try:
                await client.aclose()  # type: ignore[attr-defined]
                logger.info("MCP client closed successfully during shutdown")
            except AttributeError:
                pass
    except Exception as exc:  # pragma: no cover
        logger.warning("Failed to gracefully close LLM/MCP client: %s", exc)

    # 2. Закрытие Redis-клиентов (user_redis + memory.redis_client)
    try:
        try:
            user_redis.close()
            await user_redis.wait_closed()  # type: ignore[attr-defined]
            logger.info("user_redis closed successfully during shutdown")
        except Exception:
            pass

        from . import memory as _memory

        if getattr(_memory, "redis_client", None) is not None:
            _memory.redis_client.close()  # type: ignore[attr-defined]
            await _memory.redis_client.wait_closed()  # type: ignore[attr-defined]
            logger.info("memory.redis_client closed successfully during shutdown")
    except Exception as exc:  # pragma: no cover
        logger.warning("Failed to gracefully close Redis clients: %s", exc)


# ---- Настройка CORS -------------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "X-Requested-With",
    ],
    allow_credentials=True,
)

# ---- Эндпоинт чата ------------------------------------------------------


class ChatRequest(BaseModel):
    session_id: str
    message: str


@app.middleware("http")
async def correlation_middleware(request: Request, call_next):
    """Middleware для добавления/проброса correlation_id к каждому запросу.

    Если клиент прислал заголовок ``X-Correlation-ID`` — используем его, иначе генерируем.
    """
    incoming = request.headers.get("X-Correlation-ID")
    correlation_id = set_correlation_id(incoming)
    response = await call_next(request)
    response.headers["X-Correlation-ID"] = correlation_id
    return response


@app.post("/api/chat", dependencies=[Depends(ChatAccess)])
async def chat_endpoint(req: ChatRequest, request: Request):
    """Основной эндпоинт для чата с SSE-стримингом ответов."""
    with PerformanceContext(logger, "chat_request", session_id=req.session_id):
        # ── TTFT измерение ──
        t_start = time.monotonic()
        first_token_sent = False
        request_id = get_correlation_id()
        logger.info(
            "Chat request: %s…",
            req.message[:100],
            extra={"session_id": req.session_id, "message_length": len(req.message)},
        )

        # Зафиксируем исходный пользовательский запрос в структурированных логах,
        # чтобы сборщик метрик мог построить датасет промптов.
        try:
            logger.info(
                "User prompt",
                extra={
                    "operation": "user_prompt",
                    "session_id": req.session_id,
                    "prompt": req.message,
                    "request_id": request_id,
                    "model_name": settings.OPENAI_MODEL,
                },
            )
        except Exception:
            pass

        async def event_stream():
            async for chunk in run_graph(
                request.state.user_id, req.session_id, req.message
            ):
                nonlocal first_token_sent
                if not first_token_sent:
                    first_token_sent = True
                    ttft_ms = (time.monotonic() - t_start) * 1000
                    logger.info(
                        "TTFT",
                        extra={
                            "operation": "TTFT",
                            "session_id": req.session_id,
                            "duration_ms": round(ttft_ms, 2),
                            "request_id": request_id,
                            "model_name": settings.OPENAI_MODEL,
                        },
                    )
                yield chunk

        async def wrapped_stream():
            try:
                async for part in event_stream():
                    yield part
            finally:
                ttl_ms = (time.monotonic() - t_start) * 1000
                logger.info(
                    "TTLT",
                    extra={
                        "operation": "TTLT",
                        "session_id": req.session_id,
                        "duration_ms": round(ttl_ms, 2),
                        "request_id": request_id,
                        "model_name": settings.OPENAI_MODEL,
                    },
                )

        return EventSourceResponse(wrapped_stream())


# ---- Эндпоинты конфигурации ----------------------------------------------------


class ConfigPatch(BaseModel):
    memory_keep_pairs: Optional[int] = None
    openai_model: Optional[str] = None
    mcp_server_url: Optional[str] = None
    system_prompt: Optional[str] = None


@app.get("/api/config", dependencies=[Depends(AdminAccess())])
async def get_config():
    return {
        "memory_keep_pairs": settings.MEMORY_KEEP_PAIRS,
        "openai_model": settings.OPENAI_MODEL,  # оставляем строчное имя для совместимости UI
        "mcp_server_url": settings.MCP_SERVER_URL,
        "system_prompt": prompts.SYSTEM_PROMPT,
    }


@app.patch("/api/config", response_model=dict, dependencies=[Depends(AdminAccess())])
async def update_config(cfg: ConfigPatch):
    """Обновление конфигурации на лету без перезапуска приложения."""
    updates = {}

    if cfg.memory_keep_pairs is not None:
        if 1 <= cfg.memory_keep_pairs <= 10:
            settings.MEMORY_KEEP_PAIRS = cfg.memory_keep_pairs  # type: ignore
            updates["MEMORY_KEEP_PAIRS"] = settings.MEMORY_KEEP_PAIRS
        else:
            return {"error": "memory_keep_pairs must be 1..10"}

    if cfg.openai_model is not None:
        settings.OPENAI_MODEL = cfg.openai_model  # type: ignore
        updates["OPENAI_MODEL"] = settings.OPENAI_MODEL

        # ── Горячая перезагрузка LLM для использования новой модели ──
        from . import graph as _graph  # локальный импорт (избегаем циклов)

        try:
            # Создаём обновлённый базовый клиент через helper, учитывающий
            # особенности (temperature / reasoning) конкретной модели.
            _graph.LLM_BASE = _graph.build_chat_openai(settings.OPENAI_MODEL)

            logger.info(
                "LLM base updated with new model %s (per-request binding)",
                settings.OPENAI_MODEL,
            )
        except Exception as exc:
            logger.error("Failed to re-initialise LLM with new model: %s", exc)

    if cfg.mcp_server_url is not None:
        old_url = settings.MCP_SERVER_URL
        settings.MCP_SERVER_URL = cfg.mcp_server_url  # type: ignore
        updates["MCP_SERVER_URL"] = settings.MCP_SERVER_URL

        # ── Принудительная перезагрузка MCP клиента для нового URL ──
        from . import graph as _graph  # локальный импорт чтобы избежать циклов

        try:
            _graph._mcp_client = None  # type: ignore[attr-defined]
            _graph._mcp_client_url = None  # type: ignore[attr-defined]
            logger.info(
                "MCP client reset due to URL change (%s → %s)",
                old_url,
                settings.MCP_SERVER_URL,
            )
        except Exception as exc:  # pragma: no cover
            logger.warning("Failed to reset MCP client after URL change: %s", exc)

    if cfg.system_prompt is not None:
        from langchain_core.prompts import (  # type: ignore
            ChatPromptTemplate,
            MessagesPlaceholder,
        )

        # --- Обновление системного промпта без перезапуска ---
        # Обновляем значение системного промпта в модуле prompts и пересоздаём
        # ChatPromptTemplate для использования нового текста.
        # Дополнительно обновляем значение в модуле graph для актуальности
        # в run_graph.
        from . import graph as _graph
        from . import prompts as _prompts

        _prompts.SYSTEM_PROMPT = cfg.system_prompt  # type: ignore
        settings.SYSTEM_PROMPT = cfg.system_prompt  # type: ignore

        new_prompt_template = ChatPromptTemplate.from_messages(
            [
                ("system", _prompts.SYSTEM_PROMPT),
                MessagesPlaceholder("history"),
                ("human", "{input}"),
            ]
        )

        _prompts.prompt_template = new_prompt_template  # type: ignore
        _graph.prompt_template = new_prompt_template  # type: ignore

        updates["SYSTEM_PROMPT"] = _prompts.SYSTEM_PROMPT

    # Сохранение изменений в JSON для сохранения после перезапуска
    if updates:
        _persist_runtime_updates(updates)

    return {**updates}


# ---- Эндпоинт проверки работоспособности -----------------------------------------------------


@app.get("/api/health")
async def health_check():
    """Проверка работоспособности сервиса."""
    return {"status": "ok", "service": "langchain-bot"}


# ---- Эндпоинты аналитического промпта ------------------------------------------


class AnalyticsPromptUpdate(BaseModel):
    content: str = Field(..., description="Новое содержимое аналитического промпта")


@app.get("/api/analytics-prompt", dependencies=[Depends(DirectorAccess())])
async def get_analytics_prompt():
    analytics_file = Path(__file__).parent / "analytics_prompt.txt"
    try:
        return {"content": analytics_file.read_text(encoding="utf-8")}
    except FileNotFoundError:
        return {"content": ""}


@app.patch("/api/analytics-prompt", dependencies=[Depends(DirectorAccess())])
async def update_analytics_prompt(update: AnalyticsPromptUpdate):
    analytics_file = Path(__file__).parent / "analytics_prompt.txt"
    try:
        analytics_file.write_text(update.content, encoding="utf-8")
        from .prompts import load_analytics_prompt

        new_content = load_analytics_prompt()
        # --- Распространение изменений аналитического промпта без перезапуска ---
        from . import graph as _graph
        from . import prompts as _prompts

        _prompts.ANALYTICS_PROMPT_DEFAULT = new_content  # type: ignore
        _graph.ANALYTICS_PROMPT_DEFAULT = new_content  # type: ignore

        return {"status": "updated", "content": new_content}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Ошибка записи файла: {exc}")


# ────────────────────────── Эндпоинты истории диалогов ───────────────────────────────


class HistoryResponse(BaseModel):
    messages: list[dict]


@app.get(
    "/api/history", response_model=HistoryResponse, dependencies=[Depends(ChatAccess)]
)
async def get_history_endpoint(session_id: str, request: Request):
    """Получение истории сообщений для указанной сессии"""
    data = await memory.get_history(session_id, request.state.user_id)
    return {"messages": data}


@app.delete("/api/history", response_model=dict, dependencies=[Depends(ChatAccess)])
async def delete_history_endpoint(session_id: str, request: Request):
    """Удаление истории сообщений (сессии) текущего пользователя"""
    await memory.delete_session(request.state.user_id, session_id)
    return {"status": "deleted"}


# ────────────────────────── Эндпоинты аутентификации ───────────────────────────────


class AuthExchangeRequest(BaseModel):
    username: str
    password: str


@app.post("/api/auth/exchange")
async def exchange_username_for_token(req: AuthExchangeRequest, response: Response):
    """Обмен логина и пароля на JWT токен"""
    try:
        # Получаем хеш пароля из Redis
        stored_hash = await user_redis.get(f"user:{req.username}:password")
        if not stored_hash:
            logger.warning(f"Auth exchange: user '{req.username}' not found")
            raise HTTPException(status_code=401, detail="Invalid username or password")

        # Проверяем пароль
        if not bcrypt.checkpw(req.password.encode(), stored_hash.encode()):
            logger.warning(f"Auth exchange: invalid password for user '{req.username}'")
            raise HTTPException(status_code=401, detail="Invalid username or password")

        # Получаем роли пользователя
        scopes_raw = await user_redis.get(f"user:{req.username}:scopes") or "employee"
        scopes: list[Role] = [str(s).strip() for s in scopes_raw.split(",")]  # type: ignore

        # Генерируем JWT токен
        token = create_jwt_token(req.username, scopes)

        logger.info(
            f"Auth exchange: created JWT token for user '{req.username}' with scopes {scopes}"
        )

        # Устанавливаем токен в http-only cookie
        response.set_cookie(
            "access_token",
            token,
            httponly=True,
            secure=settings.AUTH_COOKIE_SECURE,
            samesite="Lax",
            path="/",
            max_age=60 * 60 * 24,
        )
        return {"access_token": token, "token_type": "bearer", "username": req.username}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Auth exchange error: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@app.get("/api/auth/me", dependencies=[Depends(ChatAccess)])
async def get_current_user(request: Request):
    """Получение информации о текущем пользователе"""
    return {
        "username": request.state.user_id,
        "scopes": request.state.scopes,  # Исправлен баг!
    }


@app.post("/api/auth/logout")
async def logout(response: Response):
    """Очистка авторизационной куки при выходе."""
    response.delete_cookie("access_token", path="/")
    return {"message": "Logged out successfully"}


# ────────────────────────── Управление пользователями (только для администраторов) ───────────────────────────────


class CreateUserRequest(BaseModel):
    username: str
    password: str
    scopes: list[Role] = ["employee"]


@app.post("/api/users", dependencies=[Depends(AdminAccess())])
async def create_user(req: CreateUserRequest):
    """Создание нового пользователя (только для администраторов)"""
    try:
        # Проверяем, существует ли пользователь
        exists = await user_redis.exists(f"user:{req.username}:password")
        if exists:
            raise HTTPException(status_code=409, detail="User already exists")

        # Хешируем пароль
        password_hash = bcrypt.hashpw(req.password.encode(), bcrypt.gensalt())

        # Сохраняем в Redis
        await user_redis.set(f"user:{req.username}:password", password_hash.decode())
        await user_redis.set(f"user:{req.username}:scopes", ",".join(req.scopes))

        logger.info(f"Created user '{req.username}' with scopes {req.scopes}")

        return {"status": "created", "username": req.username, "scopes": req.scopes}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Create user error: {e}")
        raise HTTPException(status_code=500, detail="Failed to create user")


@app.delete("/api/users/{username}", dependencies=[Depends(AdminAccess())])
async def delete_user(username: str):
    """Удаление пользователя (только для администраторов)"""
    try:
        # Удаляем данные пользователя
        deleted = await user_redis.delete(
            f"user:{username}:password", f"user:{username}:scopes"
        )

        if deleted == 0:
            raise HTTPException(status_code=404, detail="User not found")

        logger.info(f"Deleted user '{username}'")

        return {"status": "deleted", "username": username}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Delete user error: {e}")
        raise HTTPException(status_code=500, detail="Failed to delete user")


# ──── Вспомогательные функции для runtime_config ─────────────────────────────


def _persist_runtime_updates(new_values: dict):
    """Сохранение изменений в runtime_config.json с атомарной записью."""
    data: dict = {}
    if RUNTIME_CFG.exists():
        try:
            data = json.loads(RUNTIME_CFG.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}
    # Если пришло обновление модели в верхнем регистре – удаляем устаревший алиас
    if "OPENAI_MODEL" in new_values:
        data.pop("openai_model", None)

    data.update(new_values)

    tmp = tempfile.NamedTemporaryFile(
        "w", delete=False, dir=RUNTIME_CFG.parent, encoding="utf-8"
    )
    try:
        json.dump(data, tmp, ensure_ascii=False, indent=2)
        tmp.flush()
        pathlib.Path(tmp.name).replace(RUNTIME_CFG)
    finally:
        tmp.close()


# ────────────────────────────────────────────────────────────────────────────────
# Управление сессиями пользователя (список чатов)
# ────────────────────────────────────────────────────────────────────────────────


class SessionsResponse(BaseModel):
    sessions: list[dict]


@app.get(
    "/api/sessions", response_model=SessionsResponse, dependencies=[Depends(ChatAccess)]
)
async def list_sessions_endpoint(request: Request):
    """Получение списка всех сессий (чатов) пользователя."""
    user_id: str = request.state.user_id  # type: ignore[attr-defined]
    from .memory import list_sessions  # локальный импорт чтобы избежать циклов

    sessions = await list_sessions(user_id)
    return SessionsResponse(sessions=sessions)


# ────────────────────────── Эндпоинт переименования сессии ───────────────────────────


class SessionNameUpdate(BaseModel):
    name: str = Field(..., description="Новое имя чата", min_length=1, max_length=100)


@app.patch(
    "/api/sessions/{session_id}",
    response_model=dict,
    dependencies=[Depends(ChatAccess)],
)
async def rename_session_endpoint(
    session_id: str, req: SessionNameUpdate, request: Request
):
    """Обновление названия чата пользователя."""
    user_id: str = request.state.user_id  # type: ignore[attr-defined]
    # Сохраняем пользовательское название
    await memory.set_session_name(user_id, session_id, req.name.strip())

    # Регистрируем сессию в ZSET для отображения на других устройствах
    try:
        await memory.register_session(
            user_id,
            session_id,
            datetime.now(timezone.utc).timestamp(),
        )
    except Exception as exc:  # pragma: no cover
        logger.warning(
            "Failed to register session %s after rename: %s", session_id, exc
        )

    return {"session_id": session_id, "name": req.name.strip()}


class PromptUpdate(BaseModel):
    content: str


def get_prompt_path(prompt_name: str) -> Path:
    valid_names = [
        "global_prompt",
        "product_prompt",
        "stage_map",
        "basic_prompt",
        "analytics_prompt",
    ]
    if prompt_name not in valid_names:
        raise HTTPException(status_code=404, detail="Invalid prompt name")
    return Path(__file__).parent / f"{prompt_name}.txt"


# ────────────────────────── Управление промптами ───────────────────────────


@app.get("/api/prompts/{prompt_name}", dependencies=[Depends(DirectorAccess())])
async def get_prompt(prompt_name: str):
    """Получение содержимого промпта по имени."""
    prompt_file = get_prompt_path(prompt_name)
    try:
        return {"content": prompt_file.read_text(encoding="utf-8")}
    except FileNotFoundError:
        return {"content": ""}


@app.patch("/api/prompts/{prompt_name}", dependencies=[Depends(DirectorAccess())])
async def update_prompt(prompt_name: str, update: PromptUpdate):
    """Обновление содержимого промпта с применением изменений без перезапуска."""
    prompt_file = get_prompt_path(prompt_name)
    try:
        prompt_file.write_text(update.content, encoding="utf-8")
        new_content = prompt_file.read_text(encoding="utf-8")  # Подтверждение записи
        from . import graph as _graph
        from . import prompts as _prompts

        # Обновление соответствующих переменных в модулях
        if prompt_name == "analytics_prompt":
            _prompts.ANALYTICS_PROMPT_DEFAULT = new_content
            _graph.ANALYTICS_PROMPT_DEFAULT = new_content
        if prompt_name == "global_prompt":
            _prompts.GLOBAL_PROMPT_DEFAULT = new_content
            _graph.GLOBAL_PROMPT_DEFAULT = new_content
        if prompt_name == "basic_prompt":
            _prompts.BASIC_PROMPT_DEFAULT = new_content
            _graph.BASIC_PROMPT_DEFAULT = new_content
        if prompt_name == "product_prompt":
            _prompts.PRODUCT_PROMPT_DEFAULT = new_content
            _graph.PRODUCT_PROMPT_DEFAULT = new_content
        if prompt_name == "stage_map":
            _prompts.STAGE_MAP_PROMPT_DEFAULT = new_content
            _graph.STAGE_MAP_PROMPT_DEFAULT = new_content
        # Для других промптов просто сохраняем файл без распространения
        return {"status": "updated", "content": new_content}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Ошибка записи файла: {exc}")


if __name__ == "__main__":
    import uvicorn

    logger.info("Starting LangChain Bot server…")
    uvicorn.run(app, host="0.0.0.0", port=8000)
