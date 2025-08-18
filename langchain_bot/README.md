## LangChain Bot (FastAPI)

REST API сервис, предоставляющий чат‑бота с потоковыми ответами и доступом к Bitrix24 через MCP.

### Основные эндпоинты

- POST `/api/chat` — отправка сообщения (SSE‑стрим).
- GET `/api/history` / DELETE `/api/history` — история конкретной сессии.
- GET `/api/sessions` — список чатов пользователя; PATCH `/api/sessions/{id}` — переименование.
- GET `/api/config` / PATCH `/api/config` — чтение/изменение конфигурации (director+).
- GET `/api/prompts/{name}` / PATCH `/api/prompts/{name}` — управление промптами (director+).
- POST `/api/auth/exchange` — логин, выдача JWT в http‑only cookie.
- GET `/api/auth/me` — текущий пользователь; POST `/api/auth/logout` — выход.
- POST `/api/users` / DELETE `/api/users/{username}` — управление пользователями (admin).

### Запуск локально (в контейнере)

```bash
docker compose run --rm langchain-bot uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### Настройка логирования

Поведение управляется `LOG_LEVEL` и `LOG_FORMAT` (`simple`/`structured`).

# LangChain Bot для Bitrix24 🚀

Модульный чат-бот на **FastAPI** + **LangGraph 0.5** + **LangChain 0.3** с поддержкой **GPT-4o** и полной интеграцией в Bitrix24 через `langchain-mcp-adapters`.

Основные фичи:
1. 🔗 **LangGraph 0.5** — декларативный граф агентных состояний с потоковой генерацией токенов.
2. 🌊 **SSE-стриминг** — ответы приходят по одному токену в режиме реального времени.
3. 🛠️ **StructuredTool** — инструменты Bitrix24 автоматически валидируются через Pydantic.
4. 🧠 **Redis-память** — хранение короткой истории диалогов `session:{user}:{id}:msgs` с TTL 7 дней.
5. 🔐 **JWT-аутентификация** — три уровня доступа `employee` | `director` | `admin`, управление пользователями через Redis.
6. 📊 **Структурированные логи** — JSON-формат с `correlation_id`, метриками производительности и token-usage.
7. 🔄 **Горячая конфигурация** — PATCH `/api/config` без перезапуска контейнера, изменения сохраняются в `app/runtime_config.json` и переживают рестарт контейнера.
8. ⚡ **build_chat_openai** — универсальный билдер для ChatOpenAI, выставляет `temperature`, `reasoning`, `output_version` под конкретные модели (*o4-mini*, *o3*, *gpt-4o-mini*).
9. 🧰 **Lean-tools режим** — LLM сначала знает только `get_tools_list`, а при первом запросе загружает полный список через ноду `tool_selection`, что экономит токены и ускоряет отклик.

---
## 📂 Структура репозитория

```
langchain_bot/
├─ app/
│  ├─ main.py              # FastAPI + JWT + SSE
│  ├─ graph.py             # LangGraph workflow (agent ↔ tools)
│  ├─ prompts.py           # ChatPromptTemplate + system/analytics
│  ├─ memory.py            # Redis helper
│  ├─ auth.py              # JWT & роли
│  ├─ config.py            # Pydantic Settings
│  └─ logging_config.py    # Structured JSON-logging
├─ generate_keys.py        # CLI для управления пользователями
├─ requirements.txt        # prod-зависимости
├─ requirements-dev.txt    # dev-tools (ruff/black/pytest/...)
├─ Dockerfile(.dev)        # образы для prod/dev
```

---
## 🏗️ Архитектура

```
┌───────────────┐    ┌─────────────────┐    ┌───────────────────┐
│    FastAPI    │ ←→ │   LangGraph      │ ←→ │  MCP-Server (Bitrix)│
│  /api/* (SSE) │    │  ChatOpenAI      │    │  RPC-функции       │
└───────────────┘    └─────────────────┘    └───────────────────┘
         │
         ▼
┌─────────────────┐
│     Redis       │  ← История диалогов (TTL 7d)
└─────────────────┘
```

Соединение FastAPI ↔ MCP-Server выполняется через `MultiServerMCPClient` из пакета `langchain-mcp-adapters`.

---
## ⚡ Быстрый старт

### 1. Подготовка `.env`

```bash
cp env.example .env
# Заполните обязательные переменные:
```

| Переменная | Описание |
|------------|----------|
| `OPENAI_API_KEY` | Ключ OpenAI |
| `OPENAI_MODEL`   | gpt-4o, gpt-4o-mini и т.д. |
| `MCP_SERVER_URL` | URL сервиса `mcp-bitrix-true-langgraph` |
| `REDIS_URL`      | redis://localhost:6379/0 |
| `JWT_SECRET_KEY` | ≥64-символьный случайный секрет |
| `CORS_ORIGINS_JSON` | JSON-массив разрешённых доменов |
| `MEMORY_KEEP_PAIRS` | Сколько пар (user/assistant) хранить, 1-10 |
| `LOG_LEVEL` | Уровень логирования (DEBUG, INFO, WARNING, ERROR, CRITICAL) |
| `SYSTEM_PROMPT` | (опц.) начальный системный промпт, если нужен кастом |

### Дополнительные (опциональные) переменные:
| Переменная | Описание |
|------------|----------|
| `OPENAI_API_BASE` | URL для альтернативного API endpoint (например, OpenRouter) |
| `LOG_FORMAT` | Формат логов: `structured` (JSON) или `simple` (текст) |

Дополнительные параметры (`openai_model`, `memory_keep_pairs`, `system_prompt`, `mcp_server_url`, `log_level`, `log_format`) можно менять **во время работы** через `PATCH /api/config`.
Сервис мгновенно применит изменения и сохранит их в `runtime_config.json`, чтобы они сохранились после перезапуска.

### 2. Docker Compose (рекомендуется)

```bash
docker compose up -d langchain-bot
curl http://localhost:8000/api/health  # → {"status":"ok"}
```

### 3. Локальная разработка

```bash
cd langchain_bot
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000
```

---
## 🌐 API

| Метод | Путь | Доступ | Описание |
|-------|------|--------|----------|
| POST | `/api/auth/exchange` | public | username/password → JWT |
| GET  | `/api/auth/me`       | employee+ | Инфо о текущем юзере |
| POST | `/api/chat`          | employee+ | Отправка сообщения (SSE) |
| GET  | `/api/history`       | employee+ | История чата |
| DELETE | `/api/history`     | employee+ | Очистка истории |
| GET  | `/api/analytics-prompt` | director+ | Просмотр аналитического промпта |
| PATCH | `/api/analytics-prompt` | director+ | Обновление промпта |
| GET  | `/api/config`        | admin | Текущая конфигурация |
| PATCH | `/api/config`       | admin | Горячее изменение настроек |
| POST | `/api/users`         | admin | Создать пользователя |
| DELETE | `/api/users/{username}`   | admin | Удалить пользователя |
| GET | `/api/sessions` | employee+ | Список чатов пользователя |
| PATCH | `/api/sessions/{id}` | employee+ | Переименовать чат |
| GET | `/api/prompts/{name}` | director+ | Получить текст промпта (`global`, `basic`, `product`, `stage_map`, `analytics_prompt`) |
| PATCH | `/api/prompts/{name}` | director+ | Обновить промпт |
| GET | `/api/health` | public | Быстрый health-check контейнера |

### Пример запроса к чату

```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"session_id":"demo","message":"Покажи детали сделки 5336"}'
```
Ответ — `text/event-stream`, токены приходят строками `data: <chunk>\n\n`.

---
## 🔐 Аутентификация

Пароли и роли лежат в Redis:
```
user:<username>:password  → bcrypt-хеш
user:<username>:scopes    → admin,director,...
```
Создать пользователя / токен:
```bash
python generate_keys.py create john secret --scopes employee director
python generate_keys.py token john --scopes director
```

---
## 🧠 Память (Redis)

Ключ: `session:{user_id}:{session_id}:msgs`
- Формат элемента: `{role, message, created_at}`
- FIFO, максимум `MEMORY_KEEP_PAIRS*2` сообщений
- TTL 7 дней

---
## 🔄 Поток LangGraph

1. История загружается из Redis → `history` в промпт.
2. `ChatOpenAI` генерирует `AIMessage` (поток токенов).
3. Если присутствуют `tool_calls` → узел **tools** выполняет RPC через MCP.
4. Ответ `ToolMessage` возвращается в историю и цикл повторяется.
5. Финальное сообщение + запрос сохраняются в Redis.

---
## 📊 Логирование и метрики

Логи пишутся в stdout в JSON:
```json
{"timestamp":"...","level":"INFO","message":"Operation completed","operation":"graph_execution","duration_ms":123.4,"correlation_id":"a1b2c3d4"}
```
Поддерживаются уровни `LOG_LEVEL` (env) и простой сменой `LOG_FORMAT` на `structured`|`plain`.

---
## 🛠️ MCP-инструменты

Все функции Bitrix24 доступны через единый StructuredTool `bitrix`.
Пример аргументов, которые вернёт LLM:
```json
{"fn":"get_deal_details","args":{"deal_id":5336}}
```
Полный список RPC-функций смотрите в документации `mcp-bitrix-true-langgraph`.


---
## 🚀 Прод деплой

1. Настройте переменные окружения (см. выше).
2. Используйте `Dockerfile` (lean-prod) или `Dockerfile.dev` (debug).
3. Добавьте reverse-proxy с TLS и rate-limit.
4. Разнесите Redis в кластер, если нужен stateful HA.

---
## 🐛 Troubleshooting

| Ошибка | Причина / Решение |
|--------|------------------|
| `Invalid username or password` | Проверьте, что пользователь создан и пароль верен |
| `Bearer token required` | Отсутствует заголовок Authorization |
| `Redis connection error` | Redis не запущен либо неверный `REDIS_URL` |
| `MCP server unavailable` | Проверьте `MCP_SERVER_URL` и статус контейнера |
| CORS 4xx | Добавьте домен в `CORS_ORIGINS_JSON` |

---
© 2024 PureCustoms — LangChain Bot предназначен для внутренней автоматизации Bitrix24. Распространяется под лицензией MIT.