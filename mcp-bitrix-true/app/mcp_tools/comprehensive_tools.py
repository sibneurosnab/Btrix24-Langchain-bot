# ---- Файл: app/mcp_tools/comprehensive_tools.py ----
import logging
from typing import Any  # noqa: F401

from app.app_entry import app
from app.mcp_tools.deal_tools import (
    get_deal_activities,
    get_deal_details,
    get_deal_product_rows,
    get_deal_timeline_comments,
)

logger = logging.getLogger(__name__)


@app.tool(
    "get_deal_full_report",
    description="Полный отчёт по сделке (детали+товары+активности+комменты)",
)
async def get_deal_full_report(deal_id: int) -> dict[str, Any]:
    report: dict[str, Any] = {}
    report.update(await get_deal_details.run({"deal_id": deal_id}))
    report.update(await get_deal_product_rows.run({"deal_id": deal_id}))
    report.update(await get_deal_activities.run({"deal_id": deal_id}))
    report.update(await get_deal_timeline_comments.run({"deal_id": deal_id}))
    return report
