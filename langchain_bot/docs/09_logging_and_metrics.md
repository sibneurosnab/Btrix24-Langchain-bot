### Логирование и метрики

Структурированное логирование (`app/logging_config.py`):

- JSON‑формат с ключами: `ts`, `level`, `logger`, `message`, `correlation_id?`
- Дополнительные поля (если присутствуют): `operation`, `duration_ms`, `request_id`, `session_id`, `message_length`, `stream_tokens`, `final_messages_count`, `input_tokens`, `output_tokens`, `total_tokens`, `count_method`, `step_index`, `steps`, `tools_used`, `model_name`, `tool`, `success`, `tool_errors`, `prompt` и др.
- `PerformanceContext` - контекстный менеджер для измерения времени операций

Ключевые операции (используются в `case-metrics/`):

- `user_prompt` - исходный текст запроса пользователя (для датасета)
- `TTFT` - время до первого токена
- `TTLT` - время до последнего токена (end‑to‑end)
- `agent_step` - длительность LLM‑итерации
- `tool_call` - длительность вызова инструмента (и `success`)
- `steps_count` - количество шагов за прогон
- `token_usage` - число токенов ввода/вывода и метод подсчёта (`openai_usage`|`tiktoken_fallback`)
- `graph_completion` - итоги стрима (число токенов, финальных сообщений)
- `run_complete` - финальная отметка (steps, tools_used, tool_errors)

Настройка:

- `LOG_LEVEL`, `LOG_FORMAT` (`structured`|`simple`)
- CORS заголовки включены в приложении (`main.py`) согласно `CORS_ORIGINS_JSON`


