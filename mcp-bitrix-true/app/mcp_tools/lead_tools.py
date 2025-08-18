# ---- Файл: app/mcp_tools/lead_tools.py ----
import logging
from typing import Any, Optional  # noqa: F401

from app import services
from app.app_entry import app
from app.core.config import (
    BITRIX_ENTITY_TYPE_LEAD,
    BITRIX_OWNER_TYPE_LEAD,
    DEFAULT_LEAD_ACTIVITY_SELECT_FIELDS,
    DEFAULT_LEAD_COMMENT_SELECT_FIELDS,
    DEFAULT_LEAD_SELECT_FIELDS,
)
from app.mcp_tools.common_helpers import (
    build_date_range_filter,
    clean_comment_text,
    clean_lead_data,
    get_selected_fields,
    safe_get,
)

logger = logging.getLogger(__name__)


# 1. список лидов
@app.tool(
    name="get_lead_list",
    description=(
        "Список лидов по фильтрам Bitrix24. "
        "Поддерживает date_create_from/date_create_to и универсальные алиасы date_from/date_to."
    ),
)
async def get_lead_list(
    select_fields: Optional[list[str]] = None,
    filter_params: Optional[dict[str, Any]] = None,
    order: Optional[dict[str, str]] = None,
    start: int = 0,
    fetch_all: bool = False,
    # Aliases for convenience
    date_create_from: Optional[str] = None,
    date_create_to: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    date_modify_from: Optional[str] = None,
    date_modify_to: Optional[str] = None,
) -> dict[str, Any]:
    assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
    client = services.bitrix_client
    # Map generic date_from/date_to → specific date_create_from/date_create_to
    if not date_create_from and date_from:
        date_create_from = date_from
    if not date_create_to and date_to:
        date_create_to = date_to

    sel = get_selected_fields(select_fields, DEFAULT_LEAD_SELECT_FIELDS)
    flt = filter_params or {}
    order = order or {"ID": "ASC"}
    build_date_range_filter(
        flt, "DATE_CREATE", date_create_from, date_create_to, is_date_only=True
    )
    build_date_range_filter(
        flt, "DATE_MODIFY", date_modify_from, date_modify_to, is_date_only=True
    )
    leads = await client.call_api(
        "crm.lead.list",
        {"select": sel, "filter": flt, "order": order, "start": start},
        fetch_all=fetch_all,
    )
    logger.info(
        "Retrieved %d leads (fetch_all=%s)",
        len(leads) if isinstance(leads, list) else 0,
        fetch_all,
    )
    return {"leads": leads}


# 2. детали лида
@app.tool("get_lead_details")
async def get_lead_details(
    lead_id: int, select_fields: Optional[list[str]] = None
) -> dict[str, Any]:
    assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
    client = services.bitrix_client
    sel = get_selected_fields(select_fields, DEFAULT_LEAD_SELECT_FIELDS)
    res_raw = await client.call_api("crm.lead.get", {"id": lead_id, "select": sel})

    # Нормализуем возможные варианты ответа Bitrix (dict|list)
    lead_data: dict[str, Any] | None = None
    if isinstance(res_raw, dict):
        inner = res_raw.get("result", res_raw)
        if isinstance(inner, list):
            lead_data = inner[0] if inner else {}
        elif isinstance(inner, dict):
            lead_data = inner
    elif isinstance(res_raw, list):
        lead_data = res_raw[0] if res_raw else {}
    else:
        lead_data = {}

    if not isinstance(lead_data, dict):
        lead_data = {}
    cleaned = clean_lead_data(lead_data)
    logger.info("Retrieved details for lead %d", lead_id)
    return {"lead_details": cleaned}


# 3. активности лида
@app.tool("get_lead_activities")
async def get_lead_activities(
    lead_id: int,
    select_fields: Optional[list[str]] = None,
    fetch_all: bool = False,
) -> dict[str, Any]:
    assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
    client = services.bitrix_client
    sel = select_fields or DEFAULT_LEAD_ACTIVITY_SELECT_FIELDS
    acts = await client.call_api(
        "crm.activity.list",
        {
            "filter": {"OWNER_ID": lead_id, "OWNER_TYPE_ID": BITRIX_OWNER_TYPE_LEAD},
            "select": sel,
        },
        fetch_all=fetch_all,
    )
    logger.info(
        "Retrieved %d activities for lead %d",
        len(acts) if isinstance(acts, list) else 0,
        lead_id,
    )
    return {"activities": acts}


# 4. комментарии лида
@app.tool("get_lead_timeline_comments")
async def get_lead_timeline_comments(
    lead_id: int,
    select_fields: Optional[list[str]] = None,
    fetch_all: bool = False,
) -> dict[str, Any]:
    assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
    client = services.bitrix_client
    sel = select_fields or DEFAULT_LEAD_COMMENT_SELECT_FIELDS
    raw = await client.call_api(
        "crm.timeline.comment.list",
        {
            "filter": {"ENTITY_ID": lead_id, "ENTITY_TYPE": BITRIX_ENTITY_TYPE_LEAD},
            "select": sel,
        },
        fetch_all=fetch_all,
    )
    comments: list[str] = []
    if isinstance(raw, list):
        for item in raw:
            text = safe_get(item, "COMMENT", "")
            if not text:
                continue
            cleaned = clean_comment_text(text)
            if cleaned:
                comments.append(cleaned)
    else:
        logger.warning(
            "Unexpected response type for lead %d timeline comments: %s",
            lead_id,
            type(raw).__name__,
        )
    logger.info("Returning %d timeline comments for lead %d", len(comments), lead_id)
    return {"comments": comments}
