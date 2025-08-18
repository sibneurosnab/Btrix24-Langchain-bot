from __future__ import annotations

import asyncio
import logging
from typing import Any, Mapping  # noqa: F401

from app import services
from app.app_entry import app
from app.core.config import (
    STAGE_DEAL_NAME_MAP,
    STAGE_LEAD_NAME_MAP,
)
from app.mcp_tools.call_tools import analyze_deal_call, analyze_lead_call
from app.mcp_tools.common_helpers import (
    clean_deal_data,
    clean_lead_data,
    compute_stage_durations,
    safe_get,
    safe_len,
    unwrap,
)
from app.mcp_tools.deal_tools import get_deal_details
from app.mcp_tools.dialogue_tools import format_whatsapp_dialogue
from app.mcp_tools.lead_tools import get_lead_details

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
#                           ── ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ──                     #
# --------------------------------------------------------------------------- #
def _ensure_list(value: Any) -> list[Any]:  # ← builtin
    """
    Превращает ответ Bitrix в список.

    • list            → как есть
    • dict{result}/dict{items} → соответствующее поле
    • None / другое   → []
    """
    if isinstance(value, list):
        return value
    if isinstance(value, Mapping):
        for key in ("result", "items", "values", "value"):
            inner = value.get(key)
            if isinstance(inner, list):
                return inner
    return []


def _stage_name(stage_map: Mapping[str, str], code: str) -> str:
    """Локализует код стадии, возвращая «Unknown stage (code)» при отсутствии."""
    return stage_map.get(code, f"Unknown stage ({code})")


# --------------------------------------------------------------------------- #
#                      ──  ОСНОВНОЙ ИНСТРУМЕНТ: deep_deal_analysis  ──        #
# --------------------------------------------------------------------------- #
@app.tool(
    "deep_deal_analysis",
    description="Глубокий анализ сделки (all-in-one + метрики)",
)
async def deep_deal_analysis(
    deal_id: int,
    with_transcript: bool = True,
) -> dict[str, Any]:  # ← builtin
    assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
    client = services.bitrix_client
    logger.info("▶ deep_deal_analysis for deal %d", deal_id)

    # 1‑4. Независимые запросы запускаем параллельно
    details_task = asyncio.create_task(get_deal_details.run({"deal_id": deal_id}))
    stages_task = asyncio.create_task(
        client.call_api(
            "crm.stagehistory.list",
            {
                "entityTypeId": 2,
                "filter": {"OWNER_ID": deal_id},
                "order": {"ID": "ASC"},
                "select": ["ID", "STAGE_ID", "CREATED_TIME"],
            },
            fetch_all=True,
        )
    )
    calls_task = asyncio.create_task(
        analyze_deal_call.run({"deal_id": deal_id, "with_transcript": with_transcript})
    )
    tasks_task = asyncio.create_task(
        client.call_api(
            "crm.activity.list",
            {
                "filter": {
                    "OWNER_ID": deal_id,
                    "OWNER_TYPE_ID": 2,
                    "PROVIDER_ID": "CRM_TODO",
                },
                "select": [
                    "ID",
                    "SUBJECT",
                    "START_TIME",
                    "END_TIME",
                    "DEADLINE",
                    "COMPLETED",
                    "STATUS",
                    "RESPONSIBLE_ID",
                ],
                "order": {"START_TIME": "ASC"},
            },
            fetch_all=True,
        )
    )

    details_raw, stages_raw, calls_raw, tasks_raw = await asyncio.gather(
        details_task, stages_task, calls_task, tasks_task
    )

    # 1. Детали сделки
    details = unwrap(details_raw)
    deal_data = (
        details.get("deal_details", {})
        if isinstance(details, dict)
        else (details[0] if details else {})
    )
    deal_info = clean_deal_data(deal_data) if isinstance(deal_data, dict) else {}

    # 2. История стадий
    stages = _ensure_list(stages_raw)

    # 3. Звонки
    calls_data = unwrap(calls_raw)
    calls_list: list[Any] = (  # ← builtin
        calls_data.get("calls", [])
        if isinstance(calls_data, dict)
        else (calls_data[0] if calls_data else [])
    )

    # 4. Задачи
    tasks_list: list[Any] = _ensure_list(tasks_raw)  # ← builtin

    # 5. Диалог
    dlg_data = unwrap(
        await format_whatsapp_dialogue.run(
            {"entity_id": deal_id, "entity_type": "deal"}
        )
    )
    if isinstance(dlg_data, dict):
        dialogue = dlg_data.get("deal_dialogue", [])
        notes = dlg_data.get("deal_notes", [])
    else:
        dialogue, notes = dlg_data if isinstance(dlg_data, (list, tuple)) else ([], [])

    # 6. Метрики
    close_dt: str | None = safe_get(deal_info, "CLOSEDATE")
    stage_durations = compute_stage_durations(
        stages, closing_dt=str(close_dt) if close_dt else None
    )
    stage_durations_named = {
        _stage_name(STAGE_DEAL_NAME_MAP, k): v for k, v in stage_durations.items()
    }
    metrics: dict[str, Any] = {  # ← builtin
        "calls_count": safe_len(calls_list),
        "tasks_count": safe_len(tasks_list),
        "stage_durations": stage_durations_named,
        "status": "closed" if close_dt else "in_progress",
    }

    deal_block: dict[str, Any] = {  # ← builtin
        "deal_details": deal_info,
        "stage_history": stages,
        "calls": calls_list,
        "tasks": tasks_list,
        "whatsapp_dialogue": dialogue,
        "notes": notes,
        "metrics": metrics,
    }

    # --- Анализ лида --------------------------------------------------------
    lead_block = await _build_lead_block(client, deal_id, with_transcript)

    result = {"deal": deal_block, "lead_of_this_deal": lead_block}
    logger.info("✅ deep_deal_analysis done for deal %d", deal_id)
    return result


# --------------------------------------------------------------------------- #
#            ──  ВСПОМОГАТЕЛЬНАЯ КОРУТИНА: анализ связанного лида  ──         #
# --------------------------------------------------------------------------- #
async def _build_lead_block(
    client, deal_id: int, with_transcript: bool
) -> dict[str, Any]:  # ← builtin
    """
    Собирает расширенный отчёт по лиду, который привязан к сделке.
    Возвращает {} если лида нет.
    """
    # 0. Находим lead_id
    raw = await client.call_api(
        "crm.deal.get", {"id": deal_id, "select": ["LEAD_ID", "CONTACT_ID"]}
    )
    if isinstance(raw, list):
        raw = raw[0] if raw else {}
    lead_id = raw.get("LEAD_ID") if isinstance(raw, dict) else None
    contact_id = raw.get("CONTACT_ID") if isinstance(raw, dict) else None

    if not lead_id and contact_id:
        leads_resp = await client.call_api(
            "crm.lead.list",
            {
                "filter": {"CONTACT_ID": contact_id},
                "select": ["ID", "DATE_CREATE"],
                "order": {"DATE_CREATE": "DESC"},
                "start": 0,
            },
            fetch_all=False,
        )
        leads = _ensure_list(leads_resp)
        lead_id = leads[0]["ID"] if leads else None

    if not lead_id:
        return {}

    lead_id = int(lead_id)
    logger.info("Found lead %d for deal %d – analysing", lead_id, deal_id)

    # 1‑4. Параллельные запросы
    details_task = asyncio.create_task(get_lead_details.run({"lead_id": lead_id}))
    stages_task = asyncio.create_task(
        client.call_api(
            "crm.stagehistory.list",
            {
                "entityTypeId": 1,
                "filter": {"OWNER_ID": lead_id},
                "order": {"ID": "ASC"},
                "select": ["ID", "STATUS_ID", "CREATED_TIME"],
            },
            fetch_all=True,
        )
    )
    tasks_task = asyncio.create_task(
        client.call_api(
            "crm.activity.list",
            {
                "filter": {
                    "OWNER_ID": lead_id,
                    "OWNER_TYPE_ID": 1,
                    "PROVIDER_ID": "CRM_TODO",
                },
                "select": [
                    "ID",
                    "SUBJECT",
                    "START_TIME",
                    "END_TIME",
                    "DEADLINE",
                    "COMPLETED",
                    "STATUS",
                    "RESPONSIBLE_ID",
                ],
                "order": {"START_TIME": "ASC"},
            },
            fetch_all=True,
        )
    )
    calls_task = asyncio.create_task(
        analyze_lead_call.run({"lead_id": lead_id, "with_transcript": with_transcript})
    )

    details_raw, stages_raw, tasks_raw, calls_raw = await asyncio.gather(
        details_task, stages_task, tasks_task, calls_task
    )

    # 1. Детали лида
    lead_details = unwrap(details_raw)
    lead_data = (
        lead_details.get("lead_details", {})
        if isinstance(lead_details, dict)
        else (lead_details[0] if lead_details else {})
    )
    lead_info = clean_lead_data(lead_data) if isinstance(lead_data, dict) else {}

    # 2. История стадий
    lead_stages = _ensure_list(stages_raw)
    for st in lead_stages:
        if "STATUS_ID" in st:
            st["STAGE_ID"] = st["STATUS_ID"]

    # 3. Задачи
    lead_tasks = _ensure_list(tasks_raw)

    # 4. Звонки
    calls_data = unwrap(calls_raw)
    calls_list: list[Any] = (
        calls_data.get("calls", [])
        if isinstance(calls_data, dict)
        else (calls_data[0] if calls_data else [])
    )

    # 5. Диалог
    dlg = unwrap(
        await format_whatsapp_dialogue.run(
            {"entity_id": lead_id, "entity_type": "lead"}
        )
    )
    if isinstance(dlg, dict):
        lead_dialogue = dlg.get("lead_dialogue", [])
        lead_notes = dlg.get("lead_notes", [])
    else:
        lead_dialogue, lead_notes = dlg if isinstance(dlg, (list, tuple)) else ([], [])

    # 6. Метрики
    close_dt: str | None = safe_get(lead_info, "CLOSEDATE")
    stage_durations = compute_stage_durations(
        lead_stages, closing_dt=str(close_dt) if close_dt else None
    )
    stage_durations_named = {
        _stage_name(STAGE_LEAD_NAME_MAP, k): v for k, v in stage_durations.items()
    }

    lead_metrics = {
        "tasks_count": safe_len(lead_tasks),
        "stage_durations": stage_durations_named,
        "status": "closed" if close_dt else "in_progress",
    }

    return {
        "lead_details": lead_info,
        "stage_history": lead_stages,
        "tasks": lead_tasks,
        "calls": calls_list,
        "lead_dialogue": lead_dialogue,
        "lead_notes": lead_notes,
        "metrics": lead_metrics,
    }


# --------------------------------------------------------------------------- #
#                   ──  ОСНОВНОЙ ИНСТРУМЕНТ: deep_lead_analysis  ──           #
# --------------------------------------------------------------------------- #
@app.tool(
    "deep_lead_analysis",
    description="Глубокий анализ лида (all-in-one + метрики)",
)
async def deep_lead_analysis(
    lead_id: int,
    with_transcript: bool = True,
) -> dict[str, Any]:  # ← builtin
    assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
    client = services.bitrix_client
    logger.info("▶ deep_lead_analysis for lead %d", lead_id)

    # 1‑4. Параллельные запросы
    details_task = asyncio.create_task(get_lead_details.run({"lead_id": lead_id}))
    stages_task = asyncio.create_task(
        client.call_api(
            "crm.stagehistory.list",
            {
                "entityTypeId": 1,
                "filter": {"OWNER_ID": lead_id},
                "order": {"ID": "ASC"},
                "select": ["ID", "STATUS_ID", "CREATED_TIME"],
            },
            fetch_all=True,
        )
    )
    calls_task = asyncio.create_task(
        analyze_lead_call.run({"lead_id": lead_id, "with_transcript": with_transcript})
    )
    tasks_task = asyncio.create_task(
        client.call_api(
            "crm.activity.list",
            {
                "filter": {
                    "OWNER_ID": lead_id,
                    "OWNER_TYPE_ID": 1,
                    "PROVIDER_ID": "CRM_TODO",
                },
                "select": [
                    "ID",
                    "SUBJECT",
                    "START_TIME",
                    "END_TIME",
                    "DEADLINE",
                    "COMPLETED",
                    "STATUS",
                    "RESPONSIBLE_ID",
                ],
                "order": {"START_TIME": "ASC"},
            },
            fetch_all=True,
        )
    )

    details_raw, stages_raw, calls_raw, tasks_raw = await asyncio.gather(
        details_task, stages_task, calls_task, tasks_task
    )

    # 1. Детали лида
    details = unwrap(details_raw)
    lead_data = (
        details.get("lead_details", {})
        if isinstance(details, dict)
        else (details[0] if details else {})
    )
    lead_info = clean_lead_data(lead_data) if isinstance(lead_data, dict) else {}

    # 2. История стадий
    stages = _ensure_list(stages_raw)
    for st in stages:
        if "STATUS_ID" in st:
            st["STAGE_ID"] = st["STATUS_ID"]

    # 3. Звонки
    calls_data = unwrap(calls_raw)
    calls_list: list[Any] = (
        calls_data.get("calls", [])
        if isinstance(calls_data, dict)
        else (calls_data[0] if calls_data else [])
    )

    # 4. Задачи
    tasks_list = _ensure_list(tasks_raw)

    # 5. Диалог
    dlg_data = unwrap(
        await format_whatsapp_dialogue.run(
            {"entity_id": lead_id, "entity_type": "lead"}
        )
    )
    if isinstance(dlg_data, dict):
        dialogue = dlg_data.get("lead_dialogue", [])
        notes = dlg_data.get("lead_notes", [])
    else:
        dialogue, notes = dlg_data if isinstance(dlg_data, (list, tuple)) else ([], [])

    # 6. Метрики
    close_dt: str | None = safe_get(lead_info, "CLOSEDATE")
    stage_durations = compute_stage_durations(
        stages, closing_dt=str(close_dt) if close_dt else None
    )
    stage_durations_named = {
        _stage_name(STAGE_LEAD_NAME_MAP, k): v for k, v in stage_durations.items()
    }

    metrics: dict[str, Any] = {  # ← builtin
        "calls_count": safe_len(calls_list),
        "tasks_count": safe_len(tasks_list),
        "stage_durations": stage_durations_named,
        "status": "closed" if close_dt else "in_progress",
    }

    result = {
        "lead_details": lead_info,
        "stage_history": stages,
        "calls": calls_list,
        "tasks": tasks_list,
        "lead_dialogue": dialogue,
        "lead_notes": notes,
        "metrics": metrics,
    }

    logger.info("✅ deep_lead_analysis done for lead %d", lead_id)
    return result
