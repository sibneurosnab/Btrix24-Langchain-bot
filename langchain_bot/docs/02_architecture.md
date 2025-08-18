### Архитектура и жизненный цикл запроса

Высокоуровневые компоненты:

- FastAPI приложение (`app/main.py`) - REST API, SSE, аутентификация, конфигурация
- Агент LangGraph (`app/graph.py`) - построение графа, узлы `agent`/`tools`/`tool_selection`/`analysis`
- Промпты (`app/prompts.py` + `app/*.txt`) - системный и дополнительные контексты
- Память (`app/memory.py`) - Redis: история сообщений и список сессий
- Логирование (`app/logging_config.py`) - структурированные JSON‑логи и метрики
- Конфигурация (`app/config.py`) - pydantic settings + runtime_config.json (hot‑reload)

Жизненный цикл `POST /api/chat` (упрощённо):

1) Middleware проставляет `X-Correlation-ID` → контекст логгера
2) Старт запроса: логируется событие `user_prompt`
3) Запуск `run_graph(user_id, session_id, message)`
   - Загружается история из Redis → форматируется через `prompt_template`
   - Формируется «lean» набор инструментов: только `get_tools_list`
   - Собирается граф через `_compile_graph_with([get_tools_list] + full_tools)` для ToolNode
   - LLM биндим к «lean» набору; полные инструменты исполняет ToolNode
4) Поток событий LangGraph (v2):
   - `on_chat_model_stream` - приходят токены → SSE отдаёт чанк, на первом - лог `TTFT`
   - `on_chat_model_start/end` - метрика шага агента `agent_step`
   - `on_tool_start/end/error` - метрики `tool_call` (latency и success)
5) На завершении цепочки:
   - Лог `graph_completion`, `steps_count`, `token_usage`, `run_complete` (+флаг `tools_used`)
   - Сохранение пары user/assistant в Redis, обновление ZSET сессий
   - Отправка SSE‑события `token_usage` (JSON)

Схема взаимодействий (Mermaid):

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant F as FastAPI (main.py)
    participant A as JWT Auth (ChatAccess)
    participant G as LangGraph / run_graph
    participant L as ChatOpenAI
    participant T as ToolNode (LangGraph)
    participant M as MCP Server (Bitrix)
    participant R as Redis (memory)

    C->>F: POST /api/chat (SSE) {session_id, message}
    F->>A: verify_jwt_token (Authorization/Cookie)
    A-->>F: user_id, scopes
    Note over F: correlation_middleware → X-Correlation-ID
    F->>G: run_graph(user_id, session_id, message)

    G->>R: get_history(session_id, user_id)
    R-->>G: history messages

    G->>L: prompt (system + date + extra ctx)
    loop Streaming
        L-->>F: token
        F-->>C: SSE data: <chunk>
    end

    alt Tool calls
        L-->>T: tool_calls
        T->>M: execute RPC (Bitrix)
        M-->>T: result
        T-->>G: ToolMessage
    end

    alt First-time tools discovery (tool_selection node)
        L-->>G: tool_call get_tools_list
        G->>M: client.get_tools()
        M-->>G: tools list
        Note over G: update state.tools, rebind ChatOpenAI, minimal_context=True
        G-->>G: ToolMessage(get_tools_list: names)
    end

    opt Analytics tools
        T-->>G: ToolMessage(deep_deal_analysis | deep_lead_analysis)
        Note over G: add SystemMessage(analytics_prompt)
        G->>L: agent step with analytics context
    end

    G->>R: save_session(user_id, session_id, user_last, assistant_last)
    G-->>F: final message + usage
    F-->>C: SSE final chunk
    F-->>C: SSE {"event":"token_usage", ...}
    Note over F: logs TTFT/TTLT, agent_step, tool_call, token_usage
```
