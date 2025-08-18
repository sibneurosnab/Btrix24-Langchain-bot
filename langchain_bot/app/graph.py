"""
Граф диалогового агента для LangChain Bot.

Архитектура: langchain-mcp-adapters + ToolNode (июль 2025)
Основные компоненты:
- Управление инструментами через MCP
- Per-request изоляция LLM и инструментов
- Поддержка lean-режима с динамической загрузкой инструментов
- Обработка различных типов промптов и контекстов
"""

from __future__ import annotations

import json
import time

# Добавляем импорт текущей даты для подсказки LLM
from datetime import date
from functools import lru_cache  # кеш для _get_encoding
from typing import (  # Для свободных аргументов
    Annotated,
    AsyncGenerator,
    List,
    Mapping,
    TypedDict,
)

import tiktoken  # type: ignore  # всё ещё нужен для fallback debug
from langchain_core.messages import (  # type: ignore
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.tools import BaseTool, tool
from langchain_mcp_adapters.client import MultiServerMCPClient  # type: ignore
from langchain_openai import ChatOpenAI  # type: ignore
from langgraph.graph import END, StateGraph  # type: ignore
from langgraph.graph.message import add_messages  # Для Annotated state
from langgraph.prebuilt import ToolNode  # type: ignore

from .config import settings
from .logging_config import PerformanceContext, get_correlation_id, get_logger
from .memory import get_history_messages, save_session
from .prompts import (  # type: ignore
    ANALYTICS_PROMPT_DEFAULT,
    BASIC_PROMPT_DEFAULT,
    GLOBAL_PROMPT_DEFAULT,
    PRODUCT_PROMPT_DEFAULT,
    STAGE_MAP_PROMPT_DEFAULT,
    prompt_template,
)

logger = get_logger("graph")

# ──────────────────────────── Helpers ─────────────────────────────────────────


def _collect_recent_tool_messages(msgs: list[BaseMessage]) -> list[ToolMessage]:
    """Возвращает последовательные ToolMessage с конца истории до первого не-ToolMessage."""
    recent: list[ToolMessage] = []
    for m in reversed(msgs):
        if isinstance(m, ToolMessage):
            recent.append(m)
        else:
            break
    recent.reverse()
    return recent


# ──────────────────────────── Token utilities ─────────────


def _debug_count_tokens_fallback(text: str, model: str = settings.OPENAI_MODEL) -> int:
    """Быстрый подсчёт токенов через tiktoken для debug-логов и fallback-сценариев."""
    if not isinstance(text, str):
        return 0
    enc = _get_encoding(model)
    return len(enc.encode(text))


# ─── Кешируем encoding для оптимизации производительности ──────────
@lru_cache(maxsize=None)
def _get_encoding(model: str):
    """
    Возвращает tiktoken encoding для заданной модели.
    Отдельная функция нужна, чтобы main.py мог прогреть кодировку
    при старте приложения (warm-up) без лишнего импорта tiktoken.
    """
    try:
        return tiktoken.encoding_for_model(model)
    except KeyError:
        return tiktoken.get_encoding("cl100k_base")


# ─────────────── State ────────────────
class ChatState(TypedDict):
    messages: Annotated[List[BaseMessage], add_messages]
    session_id: str
    prompt_full: List[BaseMessage] | None
    minimal_context: bool | None
    tools_loaded: bool | None
    # ▼ Поля для per-request изоляции
    tools: List[BaseTool]
    llm: ChatOpenAI
    # ▼ Метаданные последнего вызова инструмента
    last_tool: str | None
    last_entity_id: int | None


# ─────── Базовый клиент OpenAI (создаётся один раз, затем используется повторно) ────────
LLM_BASE: ChatOpenAI | None = None


def get_llm_base() -> ChatOpenAI:
    """Возвращает (и при первом обращении создаёт) базовый `ChatOpenAI` без привязанных инструментов.

    Это устраняет лишние TCP-handshake и позволяет лишь *rebinding* инструментов
    вместо полного пересоздания клиента на каждый запрос.
    """
    global LLM_BASE
    if LLM_BASE is None:
        # Используем helper, учитывающий особенности конкретной модели
        LLM_BASE = build_chat_openai(settings.OPENAI_MODEL)
        logger.info("Base ChatOpenAI initialised once (lazy)")
    return LLM_BASE


# Единственный разделяемый MCP-клиент (пересоздаётся, если меняется MCP_SERVER_URL)
_mcp_client: MultiServerMCPClient | None = None
# Сохраняем URL, с которым был инициализирован клиент. Это позволяет «горячо»
# пересоздавать клиента, если в runtime через PATCH /api/config меняется
# settings.MCP_SERVER_URL (best practice, июль-2025).
_mcp_client_url: str | None = None


async def get_mcp_client() -> MultiServerMCPClient:
    """Возвращает разделяемый экземпляр ``MultiServerMCPClient``.

    Ключевой момент: если во время работы приложения изменился
    ``settings.MCP_SERVER_URL`` (через hot-reload эндпоинт), мы детектируем
    рассинхронизацию и пересоздаём клиент. Это гарантирует, что **все новые
    запросы** будут отправляться на актуальный URL без перезапуска сервиса.
    """

    global _mcp_client, _mcp_client_url

    current_url = settings.MCP_SERVER_URL

    # Создаём клиента, если его ещё нет, **или** если URL изменился.
    if _mcp_client is None or _mcp_client_url != current_url:
        if _mcp_client is None:
            logger.info("Creating shared MCP client…")
        else:
            logger.info(
                "Re-creating MCP client due to URL change → %s → %s",
                _mcp_client_url,
                current_url,
            )

        _mcp_client = MultiServerMCPClient(
            {
                "bitrix": {
                    "url": current_url,
                    "transport": "streamable_http",
                }
            }
        )
        _mcp_client_url = current_url
        logger.info("Shared MCP client is ready (url=%s)", current_url)

    return _mcp_client


# ──────────────────────────── Инструмент: get_tools_list ────────────────
#  Этот инструмент вызывается агентом для получения полного перечня
#  Bitrix-инструментов. По умолчанию LLM знает только об этом инструменте,
#  что позволяет не передавать десятки описаний в каждое сообщение.
#  При вызове get_tools_list, нода `tool_selection` загружает инструменты
#  через MCP и выполняет ребинд LLM.


@tool(
    description="Возвращает список доступных инструментов Bitrix24",
)
async def get_tools_list() -> str:  # type: ignore[override]
    """Делегирует MCP-серверу получение списка инструментов Bitrix24."""

    client = await get_mcp_client()
    try:
        tools = await client.get_tools()
        names = [t.name for t in tools]
        return ", ".join(names)
    except Exception as exc:  # pragma: no cover
        logger.error("get_tools_list failed: %s", exc)
        return "ERROR: failed to fetch tools"


async def init_tools_and_llm() -> None:
    """Функция оставлена для обратной совместимости: не выполняет действий."""
    logger.info("init_tools_and_llm is a no-op after per-request refactor")


# ─────────────── Nodes ────────────────
async def agent(state: ChatState):  # type: ignore[override]
    # Используем LLM из state (per-request изоляция)
    local_llm: ChatOpenAI = state["llm"]

    # Формируем системное сообщение с актуальной датой (ISO-8601),
    # чтобы модель могла подставлять правильный год/месяц в запросах.
    current_date_prompt = SystemMessage(
        content=f"Сегодня {date.today().isoformat()} (используй как текущую дату по умолчанию)"
    )

    for m in state["messages"]:
        logger.debug("SEND → %s: %s", m.__class__.__name__, m.content)

    # Порядок сообщений согласно лучшим практикам LangGraph (июль 2025):
    # 1. Системный промпт (из template) - ПЕРВЫЙ
    # 2. Дополнительные промпты (global/basic/product)
    # 3. История + сообщение пользователя

    temp_messages = list(state["messages"])  # вся история сообщений

    # Извлекаем системный промпт (первый элемент)
    system_message = (
        temp_messages[0]
        if temp_messages and isinstance(temp_messages[0], SystemMessage)
        else None
    )
    other_messages = temp_messages[1:] if system_message else temp_messages

    minimal_ctx = bool(state.get("minimal_context"))

    if minimal_ctx:
        # --- Минимальный контекст ---
        # Берём последнюю Human-реплику и все ToolMessage после неё
        reduced: list[BaseMessage] = []
        # Добавляем компактную мета-справку о последнем инструменте (если есть)
        meta_prompt: SystemMessage | None = None
        if state.get("last_tool"):
            meta_prompt = SystemMessage(
                content=(
                    "Последний вызванный инструмент: "
                    f"{state['last_tool']} (id={state.get('last_entity_id')})"
                )
            )
        for m in reversed(other_messages):
            # Сохраняем все сообщения начиная с последней Human-реплики,
            # включая AIMessage с tool_calls и последующие ToolMessage —
            # иначе OpenAI API 400 ("messages with role 'tool' must be ...").
            if isinstance(m, (ToolMessage, HumanMessage, AIMessage)):
                reduced.insert(0, m)
            if isinstance(m, HumanMessage):
                break
        final_messages: list[BaseMessage] = (
            ([system_message] if system_message else [])
            + [current_date_prompt]
            + ([meta_prompt] if meta_prompt else [])
            + reduced
        )
    else:
        # --- Полный контекст ---
        # Собираем дополнительные промпты
        additional_prompts = [current_date_prompt]
        if GLOBAL_PROMPT_DEFAULT:
            global_ctx = (
                "Общий промпт компании с сотрудниками которой ты общаешься: \n---\n"
                f"{GLOBAL_PROMPT_DEFAULT}"
            )
            additional_prompts.append(SystemMessage(content=global_ctx))
        if BASIC_PROMPT_DEFAULT:
            basic_ctx = (
                "Базовый промпт с основными инструкциями: \n---\n"
                f"{BASIC_PROMPT_DEFAULT}"
            )
            additional_prompts.append(SystemMessage(content=basic_ctx))
        if PRODUCT_PROMPT_DEFAULT:
            product_ctx = (
                "Информация о продукте и его особенностях: \n---\n"
                f"{PRODUCT_PROMPT_DEFAULT}"
            )
            additional_prompts.append(SystemMessage(content=product_ctx))
        if STAGE_MAP_PROMPT_DEFAULT:
            stage_ctx = (
                "Маппинг этапов продаж (STAGE_MAP), заменяй код стадии на ее название и используй только его: \n---\n"
                f"{STAGE_MAP_PROMPT_DEFAULT}"
            )
            additional_prompts.append(SystemMessage(content=stage_ctx))

        # Фильтруем сообщения: исключаем ToolMessage от get_tools_list
        filtered_other: list[BaseMessage] = []
        for msg in other_messages:
            # --- Пропускаем ToolMessage от get_tools_list ---
            if isinstance(msg, ToolMessage):
                tool_name = getattr(msg, "name", None) or getattr(
                    msg, "tool_name", None
                )
                if tool_name == "get_tools_list":
                    continue  # удальяем пару tool_call → tool

            # --- Пропускаем AIMessage, содержащий вызов get_tools_list ---
            if isinstance(msg, AIMessage) and getattr(msg, "tool_calls", None):
                has_list_call = False
                for call in msg.tool_calls:  # type: ignore[attr-defined]
                    if isinstance(call, Mapping):
                        if call.get("name") == "get_tools_list":
                            has_list_call = True
                            break
                    else:
                        if getattr(call, "name", None) == "get_tools_list":
                            has_list_call = True
                            break
                if has_list_call:
                    continue  # пропускаем сам AIMessage
            filtered_other.append(msg)

        # Порядок: System + Additional + History + Human (отфильтрованный)
        final_messages = (
            ([system_message] if system_message else [])
            + additional_prompts
            + filtered_other
        )

    ai_msg: AIMessage = await local_llm.ainvoke(final_messages)
    # Возвращаем ТОЛЬКО новое сообщение – add_messages сам добавит его к истории,
    # избегая экспоненциального роста списка.
    # Сбрасываем флаг minimal_context после использования
    return {
        "messages": [ai_msg],
        "prompt_full": final_messages,
        "minimal_context": False,
    }


async def analysis(state: ChatState):
    """Добавляет аналитический промпт как SystemMessage, если был вызван один из ANALYTICS_TOOLS."""
    if ANALYTICS_PROMPT_DEFAULT:
        analysis_ctx = (
            "Проанализируй результаты вызова инструмента глубокого анализа и оцени сделку/лид по критериям ниже. Отвечай в красиво оформленном виде, с использованием markdown.\n---\n"
            f"{ANALYTICS_PROMPT_DEFAULT}"
        )
        # Добавляем аналитический SystemMessage без дублирования всей истории
        return {"messages": [SystemMessage(content=analysis_ctx)]}
    # Без аналитического промпта возвращаем историю без изменений
    return {}


def route_after_agent(state: ChatState):
    last = state["messages"][-1]

    # Если LLM вызвал инструменты – решаем, куда идти далее
    if isinstance(last, AIMessage) and getattr(last, "tool_calls", None):
        # --- Сохраняем информацию о последнем запрошенном инструменте ---
        first_call = last.tool_calls[0]  # type: ignore[index]
        if isinstance(first_call, Mapping):
            state["last_tool"] = first_call.get("name")  # type: ignore[arg-type]
            raw_args = first_call.get(
                "args", first_call.get("function", {}).get("arguments", {})
            )
        else:
            state["last_tool"] = getattr(first_call, "name", None)
            raw_args = getattr(
                first_call,
                "args",
                getattr(first_call, "function", {}).get("arguments", {}),
            )

        # Унифицированный парсинг аргументов инструмента (dict или JSON-строка)
        args_dict: dict = {}
        if isinstance(raw_args, dict):
            args_dict = raw_args
        elif isinstance(raw_args, str):
            try:
                args_dict = json.loads(raw_args)
            except Exception:
                args_dict = {}

        entity_id = args_dict.get("deal_id") or args_dict.get("lead_id")
        if isinstance(entity_id, str) and entity_id.isdigit():
            try:
                entity_id = int(entity_id)
            except Exception:
                pass
        state["last_entity_id"] = entity_id if isinstance(entity_id, int) else None

        # Проверяем, есть ли среди вызовов get_tools_list
        for call in last.tool_calls:  # type: ignore[attr-defined]
            if isinstance(call, Mapping):
                name = call.get("name")
            else:
                name = getattr(call, "name", None)
            if name == "get_tools_list":
                return "tool_selection"
        # Обычные инструменты → node tools
        return "tools"

    return END


# ──────────────────────────── Node: tool_selection ───────────────────────────


async def tool_selection(state: ChatState):  # type: ignore[override]
    """Обрабатывает вызов ``get_tools_list`` и выполняет полный цикл переключения в «полный» режим инструментов.

    Шаги:
    1. Определяет ``tool_call_id``, чтобы ответить корректным ``ToolMessage``.
    2. Если инструменты уже были загружены ранее — мгновенно подтверждает «TOOLS_ALREADY_LOADED».
    3. Загружает актуальный список инструментов Bitrix24 через MCP-сервер.
    4. Обновляет ЛОКАЛЬНЫЙ список инструментов ``state["tools"]`` (сохраняет ``get_tools_list``).
    5. Ребиндит локальный ``ChatOpenAI`` к обновлённому набору инструментов и сохраняет его в `state`.
    6. Возвращает ``ToolMessage`` с CSV-строкой имён инструментов, устанавливает флаги ``minimal_context=True`` и ``tools_loaded=True``.
    """

    # 1. Определяем ID вызова, чтобы сформировать корректный ToolMessage
    last: AIMessage = state["messages"][-1]  # type: ignore[assignment]
    call_id = ""
    for call in last.tool_calls:  # type: ignore[attr-defined]
        if isinstance(call, Mapping):
            if call.get("name") == "get_tools_list":
                call_id = call.get("id", "")
                break
        else:
            if getattr(call, "name", None) == "get_tools_list":
                call_id = getattr(call, "id", "")
                break

    # 1.a Если инструменты уже загружены – быстро подтверждаем и выходим
    if state.get("tools_loaded"):
        confirmation_dupe = ToolMessage(
            tool_call_id=call_id,
            content="TOOLS_ALREADY_LOADED",
            name="get_tools_list",
        )
        return {"messages": [confirmation_dupe], "minimal_context": False}

    # 2. Загружаем инструменты через MCP
    try:
        client = await get_mcp_client()
        full_tools = await client.get_tools()
    except Exception as exc:
        logger.error("Failed to fetch tools in tool_selection: %s", exc)
        full_tools = []

    # 3. Обновляем ЛОКАЛЬНЫЙ список инструментов (сохраняя get_tools_list)
    local_tools: list[BaseTool] = state["tools"]
    get_tools_tool: BaseTool = get_tools_list  # type: ignore[assignment]
    local_tools.clear()
    local_tools.append(get_tools_tool)
    local_tools.extend(full_tools)

    logger.info(
        "tool_selection: loaded %d tools (plus get_tools_list)", len(full_tools)
    )

    # 4. Ребиндим локальный LLM к новому набору инструментов
    try:
        new_llm = get_llm_base().bind_tools(local_tools)  # type: ignore[arg-type]
        logger.info("LLM re-bound to %d tools (per-request)", len(local_tools))
    except Exception as exc:
        logger.error("Failed to rebind LLM after tool_selection: %s", exc)
        new_llm = state["llm"]  # fallback to previous

    # 5. Формируем ToolMessage с ПОЛНЫМ списком имён инструментов
    tool_names_str = ", ".join(t.name for t in full_tools)
    confirmation = ToolMessage(
        tool_call_id=call_id,
        content=tool_names_str,
        name="get_tools_list",
    )

    # 6. Возвращаем обновлённый state
    return {
        "messages": [confirmation],
        "minimal_context": True,
        "tools_loaded": True,
        "llm": new_llm,
    }


def route_after_tools(state: ChatState):
    """Проверяет, нужно ли добавить аналитику после tool-выполнения."""
    recent_tools = _collect_recent_tool_messages(state["messages"])

    invoked_tools = {
        getattr(m, "name", getattr(m, "tool_name", None))
        for m in recent_tools
        if getattr(m, "name", getattr(m, "tool_name", None))
    }

    ANALYTICS_TOOLS = {
        "deep_deal_analysis",
        "deep_lead_analysis",
    }

    # Если последний шаг – ToolMessage с ошибкой, останавливаем граф
    if any(str(m.content).startswith("ERROR") for m in recent_tools):
        return END

    if invoked_tools & ANALYTICS_TOOLS:
        return "analysis"

    return "agent"


# ────────────── Public API ────────────────
# ──────────────────────────── Helper: compile graph per request ────────────────────────────


def _compile_graph_with(tools: list[BaseTool]):
    """Собирает и компилирует граф, используя переданный набор инструментов.

    Граф собирается отдельно для каждого запроса, что гарантирует полную
    изоляцию инструментов (best practice, июль-2025).
    """
    graph = StateGraph(ChatState)
    graph.add_node("agent", agent)

    tools_node = ToolNode(tools=tools, handle_tool_errors=True)
    graph.add_node("tools", tools_node)

    graph.add_node("tool_selection", tool_selection)
    graph.add_node("analysis", analysis)
    graph.set_entry_point("agent")

    # ── Маршрутизация ──
    graph.add_conditional_edges(
        "agent",
        route_after_agent,
        {"tool_selection": "tool_selection", "tools": "tools", END: END},
    )
    graph.add_conditional_edges(
        "tools",
        route_after_tools,
        {"analysis": "analysis", "agent": "agent", END: END},
    )

    graph.add_edge("tool_selection", "agent")
    graph.add_edge("analysis", "agent")

    return graph.compile()


async def run_graph(
    user_id: str, session_id: str, user_message: str
) -> AsyncGenerator[str, None]:
    """
    Запускает граф с **пер-запросной** изоляцией инструментов и LLM.
    Используется в эндпоинте /chat.
    """
    with PerformanceContext(
        logger,
        "graph_execution",
        session_id=session_id,
        message_length=len(user_message),
    ):
        history = await get_history_messages(session_id, user_id)
        msgs = prompt_template.format_messages(history=history, input=user_message)

        # ── Счётчики токенов на основе данных OpenAI (prompt/completion) ──
        prompt_spent = 0
        completion_spent = 0

        # 1. Локальные инструменты (lean-mode)
        local_tools: list[BaseTool] = [get_tools_list]  # type: ignore[arg-type]

        # 1.a. Формируем ПОЛНЫЙ набор инструментов для ToolNode (LLM остаётся в lean-режиме)
        try:
            client = await get_mcp_client()
            full_tools = await client.get_tools()
        except Exception as exc:  # pragma: no cover
            logger.error("Failed to fetch tools for ToolNode: %s", exc)
            full_tools = []

        tools_for_node: list[BaseTool] = [get_tools_list] + full_tools  # type: ignore[arg-type]

        # 2. Локальный LLM, привязанный к текущему набору инструментов
        local_llm: ChatOpenAI = get_llm_base().bind_tools(local_tools)  # type: ignore[arg-type]

        # 3. Начальное состояние графа
        init_state: ChatState = {
            "messages": msgs,
            "session_id": session_id,
            "tools_loaded": False,
            "minimal_context": False,
            "tools": local_tools,
            "llm": local_llm,
        }

        # 4. Собираем граф под конкретный набор инструментов
        graph = _compile_graph_with(tools_for_node)

        stream_tokens = 0
        final_messages: list[BaseMessage] | None = None
        prompt_full: list[BaseMessage] | None = None

        # ── Метрики шагов агента ──
        step_index = 0
        step_started_at: float | None = None
        steps_count = 0
        tools_used = False
        # ── Метрики инструментов ──
        tool_start_times: dict[tuple[str, str], float] = {}
        tool_errors = 0

        async for event in graph.astream_events(init_state, version="v2"):
            # Детектируем использование инструментов по событиям инструмента
            try:
                if str(event.get("event", "")).startswith("on_tool_"):
                    tools_used = True
            except Exception:
                pass

            if event["event"] == "on_chat_model_stream" and event["data"].get("chunk"):
                chunk = event["data"]["chunk"]
                if isinstance(chunk, AIMessageChunk):
                    text_delta = _normalize_chunk_content(chunk.content)
                    if text_delta:
                        stream_tokens += 1
                        logger.debug("Token %s: %s", stream_tokens, text_delta)
                        yield text_delta
            elif event["event"] == "on_chat_model_start":
                # Старт новой LLM-итерации (шага агента)
                step_index += 1
                step_started_at = time.monotonic()
            elif event["event"] == "on_tool_start":
                # Фиксируем старт времени для вызова инструмента
                try:
                    tool_name = (
                        event.get("name")
                        or event.get("data", {}).get("name")
                        or event.get("data", {}).get("tool")
                        or "unknown"
                    )
                    run_id = str(
                        event.get("run_id") or event.get("data", {}).get("run_id") or ""
                    )
                    tool_start_times[(str(tool_name), run_id)] = time.monotonic()
                except Exception:
                    pass
            elif event["event"] in {"on_tool_end", "on_tool_error"}:
                # Логируем длительность вызова инструмента
                try:
                    tool_name = (
                        event.get("name")
                        or event.get("data", {}).get("name")
                        or event.get("data", {}).get("tool")
                        or "unknown"
                    )
                    run_id = str(
                        event.get("run_id") or event.get("data", {}).get("run_id") or ""
                    )
                    started = tool_start_times.pop((str(tool_name), run_id), None)
                    if started is not None:
                        duration_ms = (time.monotonic() - started) * 1000
                        success = event["event"] == "on_tool_end"
                        if not success:
                            tool_errors += 1
                        logger.info(
                            "Tool call",
                            extra=dict(
                                operation="tool_call",
                                session_id=session_id,
                                tool=str(tool_name),
                                duration_ms=round(duration_ms, 2),
                                success=success,
                                request_id=get_correlation_id(),
                                model_name=settings.OPENAI_MODEL,
                            ),
                        )
                except Exception:
                    pass
            elif event["event"] == "on_chat_model_end":
                # (логика подсчёта usage оставляем без изменений)
                # Логируем длительность шага агента, если успели зафиксировать старт
                try:
                    if step_started_at is not None:
                        duration_ms = (time.monotonic() - step_started_at) * 1000
                        logger.info(
                            "Agent step completed",
                            extra=dict(
                                operation="agent_step",
                                session_id=session_id,
                                step_index=step_index,
                                duration_ms=round(duration_ms, 2),
                                request_id=get_correlation_id(),
                                model_name=settings.OPENAI_MODEL,
                            ),
                        )
                        steps_count += 1
                        step_started_at = None
                        # Ограничение шагов отключено и не используется
                except Exception:
                    # Не прерываем поток при ошибке логирования метрик шага
                    pass

                def _extract_usage(data: dict) -> dict:  # noqa: WPS430
                    """Возвращает usage из возможных мест внутри event["data"]."""
                    # 1. Прямое поле usage (старый формат)
                    if data.get("usage"):
                        return data["usage"]

                    # 2. output = AIMessage
                    output = data.get("output")

                    # 2a. Если output – AIMessage
                    if isinstance(output, AIMessage):
                        # 2a. AIMessage.response_metadata
                        meta = getattr(output, "response_metadata", {}) or {}
                        token_usage = meta.get("token_usage", {}) or meta.get(
                            "usage", {}
                        )
                        if token_usage:
                            return token_usage
                        # 2a-extra: AIMessage.usage_metadata (новый формат, июль-25)
                        usage_meta = getattr(output, "usage_metadata", {}) or {}
                        if usage_meta:
                            # переименуем поля под привычные prompt/completion
                            return {
                                "prompt_tokens": usage_meta.get("input_tokens"),
                                "completion_tokens": usage_meta.get("output_tokens"),
                                "total_tokens": usage_meta.get("total_tokens"),
                            }

                    # 2b. Если output – dict, и там messages = [AIMessage, ...]
                    if isinstance(output, dict):
                        msgs = output.get("messages")
                        if msgs and isinstance(msgs[0], AIMessage):
                            meta = getattr(msgs[0], "response_metadata", {}) or {}
                            token_usage = meta.get("token_usage", {}) or meta.get(
                                "usage", {}
                            )
                            if token_usage:
                                return token_usage
                            usage_meta = getattr(msgs[0], "usage_metadata", {}) or {}
                            if usage_meta:
                                return {
                                    "prompt_tokens": usage_meta.get("input_tokens"),
                                    "completion_tokens": usage_meta.get(
                                        "output_tokens"
                                    ),
                                    "total_tokens": usage_meta.get("total_tokens"),
                                }

                    return {}

                usage = _extract_usage(event["data"])

                logger.debug("on_chat_model_end raw event: %s", event)

                if usage:
                    prompt_spent += usage.get("prompt_tokens", 0)
                    completion_spent += usage.get("completion_tokens", 0)
                    logger.debug("Usage captured: %s", usage)

            elif event["event"] == "on_chain_end" and "messages" in event["data"].get(
                "output", {}
            ):
                # Обновляем полный список сообщений графа на текущий шаг
                final_messages = event["data"]["output"]["messages"]
                # Захватываем из state сохранённый полный промпт, если есть
                prompt_full_candidate = event["data"]["output"].get("prompt_full")
                if prompt_full_candidate is not None:
                    prompt_full = prompt_full_candidate

        logger.info(
            "Graph execution completed",
            extra=dict(
                operation="graph_completion",
                session_id=session_id,
                stream_tokens=stream_tokens,
                final_messages_count=len(final_messages or []),
                model_name=settings.OPENAI_MODEL,
            ),
        )
        # Определяем был ли вызван хоть один инструмент (по финальным сообщениям)
        try:
            if final_messages and any(
                isinstance(m, ToolMessage) for m in final_messages
            ):
                tools_used = True
        except Exception:
            pass
        # Логируем steps_count как отдельную метрику
        try:
            logger.info(
                "Steps per run",
                extra=dict(
                    operation="steps_count",
                    session_id=session_id,
                    steps=steps_count,
                    request_id=get_correlation_id(),
                    model_name=settings.OPENAI_MODEL,
                ),
            )
        except Exception:
            pass
        messages_to_save = final_messages or msgs
        try:
            user_last = next(
                (
                    m.content
                    for m in reversed(messages_to_save)
                    if isinstance(m, HumanMessage)
                ),
                "",
            )
            assistant_last = next(
                (
                    m.content
                    for m in reversed(messages_to_save)
                    if isinstance(m, AIMessage)
                ),
                "",
            )

            # ── Отладочный разбор токенов через tiktoken (опционально) ──
            for msg in prompt_full or messages_to_save:
                try:
                    tok = _debug_count_tokens_fallback(msg.content)
                    logger.debug(
                        "token_breakdown | %-12s | %5d tok | %.100s",
                        msg.__class__.__name__,
                        tok,
                        str(msg.content).replace("\n", " ")[:100],
                    )
                except Exception:
                    pass

            # Определяем источник данных о токенах для обратной совместимости
            # 1) Если OpenAI не вернул usage (примерно 0/0) — считаем вручную через tiktoken
            if prompt_spent == 0 and completion_spent == 0:
                count_method = "tiktoken_fallback"  # счёт клиентом через tiktoken
                try:
                    source_msgs = prompt_full or messages_to_save
                    all_tokens = sum(
                        _debug_count_tokens_fallback(m.content) for m in source_msgs
                    )
                    output_tokens = _debug_count_tokens_fallback(assistant_last)
                    input_tokens = all_tokens - output_tokens
                    total_tokens = all_tokens
                except Exception:
                    # Фолбэк на нули, если tiktoken вдруг упал
                    input_tokens = 0
                    output_tokens = 0
                    total_tokens = 0
            else:
                count_method = "openai_usage"  # данные из ответа OpenAI
                input_tokens = prompt_spent  # всё, что модель прочла
                output_tokens = completion_spent  # всё, что модель сгенерировала
                total_tokens = input_tokens + output_tokens

            # Логируем usage
            logger.info(
                "Token usage",
                extra=dict(
                    operation="token_usage",
                    session_id=session_id,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    total_tokens=total_tokens,
                    count_method=count_method,
                    steps=steps_count,
                    tools_used=tools_used,
                    request_id=get_correlation_id(),
                    model_name=settings.OPENAI_MODEL,
                ),
            )

            # Сохраняем историю диалога
            await save_session(
                user_id,
                session_id,
                user_last,
                assistant_last,
                settings.MEMORY_KEEP_PAIRS,
            )

            # Отправляем SSE-событие с информацией о токенах
            yield json.dumps(
                {
                    "event": "token_usage",
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "total_tokens": total_tokens,
                    "steps": steps_count,
                    "tools_used": tools_used,
                },
                ensure_ascii=False,
            )
        except Exception as exc:  # pragma: no cover
            logger.error("Failed to save session: %s", exc)

        # Финальная отметка завершения прогона
        try:
            logger.info(
                "Run complete",
                extra=dict(
                    operation="run_complete",
                    session_id=session_id,
                    steps=steps_count,
                    tools_used=tools_used,
                    tool_errors=tool_errors,
                    request_id=get_correlation_id(),
                    model_name=settings.OPENAI_MODEL,
                ),
            )
        except Exception:
            pass


# ──────────────────────────── OpenAI helper ────────────────────────────


def build_chat_openai(model: str) -> ChatOpenAI:
    """Возвращает ChatOpenAI c корректными параметрами под конкретную модель.

    Для новых моделей *o4-mini* и *o3* параметр ``temperature`` не поддерживается
    (OpenAI API возвращает 400).  В таком случае мы исключаем его и добавляем
    экспериментальный параметр ``reasoning`` с уровнем *medium* – согласно
    официальной документации (июль-2025).
    Для всех прочих моделей выставляем ``temperature=0`` для детерминированного
    вывода.
    """

    model_lower = model.lower()

    # --- Правила под конкретные модели -----------------------------------
    # 1) GPT-4o-mini (id: «gpt-4o-mini») → temperature=0, reasoning не требуется.
    if model_lower == "gpt-4o-mini":
        return ChatOpenAI(
            model=model,
            streaming=True,
            temperature=0,
            stream_usage=True,
            model_kwargs={"stream_options": {"include_usage": True}},
        )

    # 2) o4-mini и o3 → temperature не передаётся, reasoning «medium».
    if model_lower in {"o4-mini", "o3"}:
        # «responses/v1» не принимает параметр stream_options (ошибка TypeError),
        # поэтому используем только stream_usage=True для подсчёта токенов.
        return ChatOpenAI(
            model=model,
            streaming=True,
            stream_usage=True,
            reasoning={"effort": "medium"},
            output_version="responses/v1",
        )

    # 3) Остальные модели → temperature=0 по умолчанию.
    return ChatOpenAI(
        model=model,
        streaming=True,
        temperature=0,
        stream_usage=True,
        model_kwargs={"stream_options": {"include_usage": True}},
    )


# ──────────────────────────── Stream helpers ────────────────────────────


def _normalize_chunk_content(content):  # noqa: WPS430
    """Преобразует content из ``AIMessageChunk`` в плоский текст.

    Для старого формата content - это строка. Для ``responses/v1`` модель
    возвращает список объектов вида::

        [{"id": "rs_…", "type": "reasoning", …},
         {"type": "text", "text": "Доб", "index": 1},
         {"type": "text", "text": "рый", "index": 1}]

    Обрабатываются только объекты с ``type == 'text'``, которые конкатенируются.
    Reasoning и служебные метаданные игнорируются. Если content - строка,
    возвращается как есть.
    """

    # 1. Старый формат - строка
    if isinstance(content, str):
        return content

    # 2. Новый формат - список частей
    if isinstance(content, list):
        text_parts: list[str] = []
        for part in content:
            # Обрабатываем только словари с типом "text"
            if isinstance(part, dict) and part.get("type") == "text":
                text_parts.append(part.get("text", ""))
        return "".join(text_parts)

    # 3. Неожиданный формат - безопасное преобразование в строку
    try:
        return str(content)
    except Exception:  # pragma: no cover - безопасный fallback
        return ""
