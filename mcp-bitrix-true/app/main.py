# main.py – точка входа MCP-сервера (FastMCP 2.9, HTTP transport)
import json
import logging

import uvicorn
from starlette.requests import Request
from starlette.responses import JSONResponse, StreamingResponse

# app  — объект FastMCP; http_app — Starlette-обёртка
from app.app_entry import app, http_app
from app.lib.log_helpers import sanitize_for_logging  # type: ignore

# ─────────── настройка логов ───────────
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("main")

# приглушаем подробные URL-логи httpx
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

# ─────────── middleware для отладки ───────────


@http_app.middleware("http")
async def log_requests(request: Request, call_next):
    """Логирование всех входящих запросов для отладки"""
    logger.info(f"Incoming request: {request.method} {request.url.path}")
    headers_dict = dict(request.headers)
    # Маскируем чувствительные заголовки
    if "cookie" in headers_dict:
        headers_dict["cookie"] = "***MASKED***"
    safe_headers = sanitize_for_logging(headers_dict)
    logger.info(f"Headers: {safe_headers}")

    # Читаем тело запроса для логирования (только для POST)
    if request.method == "POST":
        body = await request.body()
        # Не пытаемся логировать полный JSON (может содержать секреты); ограничим длину
        logger.info(f"Body: {body.decode('utf-8', errors='ignore')[:500]}")
        # Восстанавливаем тело запроса для дальнейшей обработки
        request._body = body

    response = await call_next(request)
    logger.info(f"Response status: {response.status_code}")
    return response


# ─────────── кастомные маршруты ───────────


@app.custom_route("/health", methods=["GET"])
async def health(request: Request) -> JSONResponse | StreamingResponse:
    """
    Health-чек, совместимый с SSE и обычными HTTP-запросами.

    - Для клиентов, запрашивающих 'text/event-stream', отвечает SSE-событием.
    - Для остальных – обычным JSON.
    """
    try:
        logger.info("Health check: preparing response...")
        tools = await app.get_tools()
        tool_names = list(tools)
        logger.info(f"Health check successful, found {len(tool_names)} tools.")

        health_data = {
            "status": "ok",
            "service": "mcp-bitrix-true",
            "tools": tool_names,
        }

        # Если клиент ждет SSE (как langchain-bot)
        if request.headers.get("accept") == "text/event-stream":

            async def stream_generator():
                yield f"data: {json.dumps(health_data)}\n\n"

            return StreamingResponse(stream_generator(), media_type="text/event-stream")

        # Для обычных запросов (e.g. curl, browser)
        return JSONResponse(health_data)

    except Exception as exc:  # pragma: no cover
        logger.exception("Health check CRITICALLY failed: %s", exc)
        return JSONResponse({"status": "error", "error": str(exc)}, status_code=500)


# ─────────── запуск через Uvicorn ───────────


def main() -> None:
    logger.info("Starting FastMCP server (HTTP transport)…")
    uvicorn.run(
        http_app,  # ← Starlette-приложение из app.http_app()
        host="0.0.0.0",
        port=8000,
        log_level="info",
        lifespan="on",  # корректный startup/shutdown
    )


if __name__ == "__main__":
    main()
