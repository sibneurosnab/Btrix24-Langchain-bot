# ---- Файл: app/mcp_tools/aggregation_tools.py ----
import logging
from typing import Any, Optional  # noqa: F401

from app import services
from app.app_entry import app
from app.mcp_tools.common_helpers import build_date_range_filter, safe_get

logger = logging.getLogger(__name__)


@app.tool(
    name="get_deals_value_aggregate",
    description="Сумма и количество сделок (opportunity). Принимает date_from/date_to в формате YYYY-MM-DD или ISO-8601.",
)
async def get_deals_value_aggregate(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    responsible_id: Optional[int] = None,
) -> dict[str, Any]:
    assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
    client = services.bitrix_client
    flt: dict[str, Any] = {}
    build_date_range_filter(flt, "DATE_CREATE", date_from, date_to)
    if responsible_id:
        flt["ASSIGNED_BY_ID"] = responsible_id
    deals = await client.call_api(
        "crm.deal.list",
        {"filter": flt, "select": ["OPPORTUNITY"]},
        fetch_all=True,
    )
    total = 0.0
    for d in deals:
        val = safe_get(d, "OPPORTUNITY")
        try:
            total += float(val or 0)
        except Exception:
            logger.warning("Bad OPPORTUNITY value %s in deal %s", val, d)
    return {"total_value": total, "deals_count": len(deals)}


@app.tool(
    "get_leads_count_aggregate",
    description="Кол-во лидов за период. Принимает date_from/date_to в формате YYYY-MM-DD или ISO-8601.",
)
async def get_leads_count_aggregate(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    responsible_id: Optional[int] = None,
) -> dict[str, Any]:
    assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
    client = services.bitrix_client
    flt: dict[str, Any] = {}
    build_date_range_filter(flt, "DATE_CREATE", date_from, date_to)
    if responsible_id:
        flt["ASSIGNED_BY_ID"] = responsible_id
    count = await client.call_api(
        "crm.lead.list",
        {"filter": flt, "select": ["ID"]},
        count_items_only=True,
    )
    return {"leads_count": count}
