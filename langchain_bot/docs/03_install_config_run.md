### Установка, конфигурация и запуск

Зависимости:

- Python 3.11+
- Redis (локально или в Docker)

Вариант A. Docker Compose (рекомендуется)

```bash
docker compose up -d langchain-bot
curl http://localhost:8000/api/health
```

Вариант B. Локально (dev)

```bash
cd langchain_bot
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000
```

Пример `.env` (ключевые переменные):

```
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
MCP_SERVER_URL=http://mcp-bitrix-true-langgraph:8000
REDIS_URL=redis://localhost:6379/0
JWT_SECRET_KEY=<случайная_строка_>=64символа
CORS_ORIGINS_JSON=["http://localhost:3000"]
LOG_LEVEL=INFO
LOG_FORMAT=structured
MEMORY_KEEP_PAIRS=5
```

Health‑check:

```bash
curl http://localhost:8000/api/health
```

Горячая конфигурация (без рестарта):

- `PATCH /api/config` - изменяет параметры на лету и сохраняет их в `app/runtime_config.json` (атомарная запись)
- Поля: `memory_keep_pairs`, `openai_model`, `mcp_server_url`, `system_prompt`

Порядок источников конфигурации (`app/config.py`): init → runtime_config.json → env → .env‑secrets. Свойство `CORS_ORIGINS` парсит `CORS_ORIGINS_JSON`.
