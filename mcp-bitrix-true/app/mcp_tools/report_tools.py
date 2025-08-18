# ---- Файл: app/mcp_tools/report_tools.py ----
import logging
from typing import Any, Optional  # noqa: F401

from app import services
from app.app_entry import app
from app.mcp_tools.common_helpers import build_date_range_filter

logger = logging.getLogger(__name__)

# ────────────────────────────────────────────────────────────
# Единственная версия инструмента «Воронка сделок по стадиям»


@app.tool(
    "get_sales_funnel_deals",
    description="Воронка сделок по стадиям (гибкий формат ID). Принимает date_from/date_to как YYYY-MM-DD или ISO-8601.",
)
async def get_sales_funnel_deals(
    pipeline_id: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    responsible_id: Optional[str] = None,
) -> dict[str, Any]:
    client = services.bitrix_client
    flt: dict[str, Any] = {}
    if pipeline_id is not None:
        try:
            flt["CATEGORY_ID"] = int(pipeline_id)
        except (ValueError, TypeError):
            logger.warning("Некорректный pipeline_id: %s", pipeline_id)
    if responsible_id is not None:
        try:
            flt["ASSIGNED_BY_ID"] = int(responsible_id)
        except (ValueError, TypeError):
            logger.warning("Некорректный responsible_id: %s", responsible_id)
    build_date_range_filter(flt, "DATE_CREATE", date_from, date_to, is_date_only=True)
    stats = await client.call_api(
        "crm.deal.list",
        {"filter": flt, "select": ["STAGE_ID"]},
        count_items_only=True,
        group_by="STAGE_ID",
    )
    return {"funnel": stats}
