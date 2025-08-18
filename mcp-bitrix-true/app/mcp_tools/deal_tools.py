# ---- Файл: app/mcp_tools/deal_tools.py ----
from typing import Any, Optional  # noqa: F401

from app import services
from app.app_entry import app
from app.core.config import (
    BITRIX_ENTITY_TYPE_DEAL,
    BITRIX_OWNER_TYPE_DEAL,
    DEFAULT_DEAL_ACTIVITY_SELECT_FIELDS,
    DEFAULT_DEAL_COMMENT_SELECT_FIELDS,
    DEFAULT_DEAL_SELECT_FIELDS,
)
from app.lib.logging_config import get_logger
from app.mcp_tools.common_helpers import (
    build_date_range_filter,
    clean_comment_text,
    clean_deal_data,
    get_selected_fields,
    safe_get,
)

logger = get_logger(__name__)


# 1. список сделок
@app.tool(
    name="get_deal_list",
    description=(
        "Список сделок по фильтрам Bitrix24. "
        "Поддерживает date_create_from/date_create_to и более общие алиасы date_from/date_to."
    ),
)
async def get_deal_list(
    select_fields: Optional[list[str]] = None,
    filter_params: Optional[dict[str, Any]] = None,
    order: Optional[dict[str, str]] = None,
    start: int = 0,
    fetch_all: bool = False,
    # Aliases for backward compatibility / simpler LLM calls
    date_create_from: Optional[str] = None,
    date_create_to: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    close_date_from: Optional[str] = None,
    close_date_to: Optional[str] = None,
    begin_date_from: Optional[str] = None,
    begin_date_to: Optional[str] = None,
) -> dict[str, Any]:
    assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
    client = services.bitrix_client
    # Map generic date_from/date_to → specific date_create_from/date_create_to
    if not date_create_from and date_from:
        date_create_from = date_from
    if not date_create_to and date_to:
        date_create_to = date_to

    sel = get_selected_fields(select_fields, DEFAULT_DEAL_SELECT_FIELDS)
    flt = filter_params or {}
    order = order or {"ID": "ASC"}
    build_date_range_filter(
        flt, "DATE_CREATE", date_create_from, date_create_to, is_date_only=True
    )
    build_date_range_filter(flt, "CLOSEDATE", close_date_from, close_date_to)
    build_date_range_filter(flt, "BEGINDATE", begin_date_from, begin_date_to)
    deals = await client.call_api(
        "crm.deal.list",
        {"select": sel, "filter": flt, "order": order, "start": start},
        fetch_all=fetch_all,
    )
    logger.info(
        "Retrieved %d deals (fetch_all=%s)",
        len(deals) if isinstance(deals, list) else 0,
        fetch_all,
    )
    return {"deals": deals}


# 2. детали сделки
@app.tool(name="get_deal_details", description="Детали сделки")
async def get_deal_details(
    deal_id: int, select_fields: Optional[list[str]] = None
) -> dict[str, Any]:
    assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
    client = services.bitrix_client
    sel = get_selected_fields(select_fields, DEFAULT_DEAL_SELECT_FIELDS)
    res_raw = await client.call_api("crm.deal.get", {"ID": deal_id, "select": sel})

    # Нормализуем возможные варианты ответа Bitrix (dict|list)
    deal_data: dict[str, Any] | None = None
    if isinstance(res_raw, dict):
        inner = res_raw.get("result", res_raw)
        if isinstance(inner, list):
            deal_data = inner[0] if inner else {}
        elif isinstance(inner, dict):
            deal_data = inner
    elif isinstance(res_raw, list):
        deal_data = res_raw[0] if res_raw else {}
    else:
        deal_data = {}

    if not isinstance(deal_data, dict):
        deal_data = {}
    cleaned = clean_deal_data(deal_data)
    cleaned.pop("TAX_VALUE", None)  # убираем лишнее системное поле
    logger.info("Retrieved details for deal %d", deal_id)
    return {"deal_details": cleaned}


# 3. товарные позиции
@app.tool("get_deal_product_rows")
async def get_deal_product_rows(deal_id: int) -> dict[str, Any]:
    assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
    client = services.bitrix_client
    rows = await client.call_api("crm.deal.productrows.get", {"id": deal_id})
    logger.info(
        "Retrieved %d product rows for deal %d",
        len(rows) if isinstance(rows, list) else (1 if rows else 0),
        deal_id,
    )
    return {"product_rows": rows}


# 4. активности сделки
@app.tool("get_deal_activities")
async def get_deal_activities(
    deal_id: int,
    select_fields: Optional[list[str]] = None,
    fetch_all: bool = False,
) -> dict[str, Any]:
    assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
    client = services.bitrix_client
    sel = select_fields or DEFAULT_DEAL_ACTIVITY_SELECT_FIELDS
    acts = await client.call_api(
        "crm.activity.list",
        {
            "filter": {"OWNER_ID": deal_id, "OWNER_TYPE_ID": BITRIX_OWNER_TYPE_DEAL},
            "select": sel,
        },
        fetch_all=fetch_all,
    )
    logger.info(
        "Retrieved %d activities for deal %d",
        len(acts) if isinstance(acts, list) else 0,
        deal_id,
    )
    return {"activities": acts}


# 5. комментарии таймлайна (WhatsApp + заметки)
@app.tool("get_deal_timeline_comments")
async def get_deal_timeline_comments(
    deal_id: int,
    select_fields: Optional[list[str]] = None,
    fetch_all: bool = False,
) -> dict[str, Any]:
    assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
    client = services.bitrix_client
    sel = select_fields or DEFAULT_DEAL_COMMENT_SELECT_FIELDS
    raw = await client.call_api(
        "crm.timeline.comment.list",
        {
            "filter": {"ENTITY_ID": deal_id, "ENTITY_TYPE": BITRIX_ENTITY_TYPE_DEAL},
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
            "Unexpected response type for deal %d timeline comments: %s",
            deal_id,
            type(raw).__name__,
        )
    logger.info("Returning %d timeline comments for deal %d", len(comments), deal_id)
    return {"comments": comments}
