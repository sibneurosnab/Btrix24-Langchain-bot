### Обзор сервиса langchain_bot

LangChain Bot - FastAPI‑сервис для чат‑бота с потоковыми ответами (SSE) и доступом к инструментам Bitrix24 через MCP (Model Context Protocol). Сервис реализует:

- Стриминг ответов модели (SSE) с измерением TTFT/TTLT
- Агентный граф на LangGraph (узлы agent/tools/tool_selection/analysis)
- Вызов инструментов Bitrix24 через `langchain-mcp-adapters`
- Короткую память диалога в Redis (история по сессиям, TTL)
- JWT‑аутентификацию, роли `employee`/`director`/`admin` и CRUD пользователей
- Горячую конфигурацию без рестарта (модель, промпт, MCP URL)
- Структурированные JSON‑логи с метриками производительности

Основные технологии:

- FastAPI, sse-starlette (SSE)
- LangChain, LangGraph, ChatOpenAI
- Redis asyncio
- python-jose (JWT), bcrypt