# ---- Файл: app/mcp_tools/manager_tools.py ----
"""
Сводный отчёт по менеджеру за период.
"""
import logging
from typing import Any, Optional  # noqa: F401

from app import services
from app.app_entry import app
from app.mcp_tools.common_helpers import build_date_range_filter, safe_get

logger = logging.getLogger(__name__)


@app.tool(
    "get_manager_report",
    description="Сводный отчёт по менеджеру. Принимает date_from/date_to в формате YYYY-MM-DD или ISO-8601.",
)
async def get_manager_report(
    manager_id: int,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> dict[str, Any]:
    client = services.bitrix_client

    if client is None:
        raise RuntimeError(
            "BitrixAPIClient не инициализирован – проверьте конфигурацию подключения к Bitrix24."
        )

    # Лиды
    flt_leads: dict[str, Any] = {"ASSIGNED_BY_ID": manager_id}
    build_date_range_filter(flt_leads, "DATE_CREATE", date_from, date_to)
    leads_count = await client.call_api(
        "crm.lead.list",
        {"filter": flt_leads, "select": ["ID"]},
        count_items_only=True,
    )

    # Сделки
    flt_deals: dict[str, Any] = {"ASSIGNED_BY_ID": manager_id}
    build_date_range_filter(flt_deals, "DATE_CREATE", date_from, date_to)
    deals = await client.call_api(
        "crm.deal.list",
        {"filter": flt_deals, "select": ["OPPORTUNITY"]},
        fetch_all=True,
    )
    total_sum = 0.0
    for d in deals:
        val: Any = safe_get(d, "OPPORTUNITY")
        if isinstance(val, (int, float, str)):
            try:
                total_sum += float(val)
            except (ValueError, TypeError):
                logger.warning("Bad OPPORTUNITY value %s in deal %s", val, d)
        else:
            logger.warning(
                "Unexpected OPPORTUNITY datatype %s in deal %s", type(val), d
            )
    deals_count = len(deals)
    avg_check = total_sum / deals_count if deals_count else 0

    logger.info(
        "Manager %s report: leads=%d, deals=%d, sum=%.2f",
        manager_id,
        leads_count,
        deals_count,
        total_sum,
    )

    return {
        "manager_id": manager_id,
        "period": {"from": date_from, "to": date_to},
        "leads_count": leads_count,
        "deals_count": deals_count,
        "total_deals_value": total_sum,
        "average_deal_value": avg_check,
    }
