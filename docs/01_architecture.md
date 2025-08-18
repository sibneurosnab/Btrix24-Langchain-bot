## Архитектура

Система состоит из трёх сервисов (Docker):

- UI (`Next.js`) — чат‑интерфейс, авторизация по JWT (http‑only cookie), SSE‑приём ответов.
- LangChain Bot (`FastAPI`) — LangGraph‑агент, потоковая генерация, интеграция с MCP и Redis.
- MCP Bitrix (`FastMCP`) — HTTP JSON‑RPC над Bitrix24, множество инструментов для чтения/аналитики.

Связи:

- UI → Bot: REST + SSE, JWT‑cookie автоматически отправляется браузером.
- Bot → MCP: JSON‑RPC через `langchain-mcp-adapters`.
- Bot ↔ Redis: история диалога, учётные записи.

Ключевые решения:

- Lean‑режим инструментов: модель знает только `get_tools_list` и подгружает остальные по требованию.
- Per‑request изоляция: на каждый запрос формируется локальный набор инструментов и привязка к LLM.
- Горячие изменения: `/api/config` и `/api/prompts/*` обновляют настройки/промпты без рестартов (persist в `runtime_config.json`).

