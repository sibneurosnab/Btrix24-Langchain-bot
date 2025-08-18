## Агент и промпты

Агент построен на LangGraph. Основные ноды:

- `agent` — вызов ChatOpenAI; собирает контекст: системный промпт, дата, глобальные/базовые/продуктовые/стадии.
- `tool_selection` — обрабатывает `get_tools_list`: загружает полный список инструментов из MCP, делает rebind LLM, включает `minimal_context` для следующего шага.
- `tools` — `ToolNode` с полным набором инструментов.
- `analysis` — добавляет аналитический системный промпт, если был `deep_deal_analysis`/`deep_lead_analysis`.

Lean‑режим: изначально модель знает только `get_tools_list`, полный список добавляется динамически. История чата ограничена `MEMORY_KEEP_PAIRS` (по умолчанию 5).

Промпты редактируются через API `/api/prompts/{name}` и применяются без рестарта. Доступные файлы:

- `global_prompt.txt`, `basic_prompt.txt`, `product_prompt.txt`, `stage_map.txt`, `analytics_prompt.txt`.

Системный промпт может быть обновлён через `PATCH /api/config` (поле `system_prompt`); изменения сохраняются в `app/runtime_config.json` с ключом `SYSTEM_PROMPT` и применяются мгновенно.

