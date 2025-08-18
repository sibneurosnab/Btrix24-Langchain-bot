## Развёртывание

### Переменные окружения (.env)

- OpenAI: `OPENAI_API_KEY`, `OPENAI_MODEL` (по умолчанию `gpt-4o-mini`).
- Bitrix24: `BITRIX_WEBHOOK_URL` или OAuth‑набор (`BITRIX_DOMAIN`, `BITRIX_CLIENT_ID`, `BITRIX_CLIENT_SECRET`, `BITRIX_REFRESH_TOKEN`).
- Redis: `REDIS_URL` (по умолчанию `redis://redis-aprokat:6379/0`).
- Auth: `JWT_SECRET_KEY` (>= 64 символов), `AUTH_COOKIE_SECURE` (True для продакшена).
- CORS: `CORS_ORIGINS_JSON` (JSON‑массив доменов UI).
- MCP: `MCP_SERVER_URL` (обычно `http://mcp-bitrix-true-langgraph:8000`).

### Запуск

```bash
docker compose up -d --build
```

UI: `http://localhost:3030`.

### Health‑checks

- Bot: `GET http://langchain-bot:8000/api/health`
- MCP: `GET http://mcp-bitrix-true-langgraph:8000/health`

### Горячие изменения

- `/api/config` — изменение модели, памяти, MCP URL, системного промпта (persist в `app/runtime_config.json`).
- `/api/prompts/{name}` — обновление контекста (global/basic/product/stage_map/analytics).

