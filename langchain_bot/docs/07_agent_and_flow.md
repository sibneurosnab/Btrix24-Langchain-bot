### Агент и граф (LangGraph)

Состояние (`ChatState`, `app/graph.py`):

- `messages` (Annotated[List[BaseMessage], add_messages])
- `session_id`, `prompt_full?`, `minimal_context?`, `tools_loaded?`
- `tools` (list[BaseTool]) и `llm` (ChatOpenAI) - per‑request изоляция
- `last_tool?`, `last_entity_id?` - для метаподсказки

Узлы графа:

- `agent` - формирует сообщения для LLM; два режима контекста:
  - полный контекст: добавляет дополнительные промпты (global/basic/product/stage_map) + дата
  - минимальный контекст: последняя `HumanMessage` + связанные `AIMessage`/`ToolMessage` + дата (+метаподсказка по последнему инструменту)
- `tools` - `ToolNode` с `handle_tool_errors=True`; исполняет MCP‑инструменты
- `tool_selection` - обработка вызова `get_tools_list`:
  - загружает полный список инструментов через MCP
  - ребиндит локальный LLM к расширенному набору
  - возвращает `ToolMessage` с CSV имён инструментов и включает `minimal_context=True`
- `analysis` - добавляет `SystemMessage` с аналитическим промптом при вызовах `deep_deal_analysis`/`deep_lead_analysis`

Маршрутизация:

- после `agent`: если есть `tool_calls` → `tool_selection` при вызове `get_tools_list`, иначе `tools`; иначе `END`
- после `tools`: при наличии аналитических инструментов → `analysis`, иначе `agent`/`END`

Lean‑режим инструментов:

- LLM изначально знает только `get_tools_list` (экономия токенов)
- Полный список инструментов подгружается по запросу и используется как в `ToolNode`, так и в локальном LLM после `tool_selection`


