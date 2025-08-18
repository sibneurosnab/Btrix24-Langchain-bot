# ---- Файл: app/mcp_tools/stage_tools.py ----
"""
Массовая аналитика по длительности этапов (ср. время в каждой стадии).
WARNING: может быть тяжёлым – обходит все сделки, затем stagehistory.
"""
import asyncio
import logging
from typing import Any, Optional  # noqa: F401

from app import services
from app.app_entry import app
from app.core.config import STAGE_DEAL_NAME_MAP
from app.mcp_tools.common_helpers import (
    build_date_range_filter,
    compute_stage_durations,
)

logger = logging.getLogger(__name__)


@app.tool(
    "get_stage_duration_stats",
    description="Среднее время в стадиях по множеству сделок. Принимает date_from/date_to в формате YYYY-MM-DD или ISO-8601.",
)
async def get_stage_duration_stats(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    pipeline_id: Optional[int] = None,
    responsible_id: Optional[int] = None,
    max_deals: int = 200,
) -> dict[str, Any]:
    """
    Возвращает среднюю длительность (сек) по стадиям для выборки сделок.
    Ограничено max_deals для контроля нагрузки.
    """
    client = services.bitrix_client
    flt: dict[str, Any] = {}
    if pipeline_id:
        flt["CATEGORY_ID"] = pipeline_id
    if responsible_id:
        flt["ASSIGNED_BY_ID"] = responsible_id
    build_date_range_filter(flt, "DATE_CREATE", date_from, date_to)

    deals = await client.call_api(
        "crm.deal.list",
        {
            "select": ["ID", "CLOSEDATE"],
            "filter": flt,
            "order": {"ID": "DESC"},
            "start": 0,
        },
        fetch_all=True,
    )
    deals = deals[:max_deals]

    logger.info("Computing stage stats for %d deals", len(deals))

    async def _durations_for_deal(d: dict[str, Any]) -> dict[str, int]:
        st_hist = await client.call_api(
            "crm.stagehistory.list",
            {
                "entityTypeId": 2,
                "filter": {"OWNER_ID": d["ID"]},
                "order": {"ID": "ASC"},
                "select": ["STAGE_ID", "CREATED_TIME"],
            },
            fetch_all=True,
        )
        if isinstance(st_hist, dict) and "items" in st_hist:
            st_hist = st_hist["items"]
        return compute_stage_durations(st_hist, closing_dt=d.get("CLOSEDATE"))

    tasks = [_durations_for_deal(d) for d in deals]
    results: list[dict[str, int]] = await asyncio.gather(*tasks)

    total: dict[str, int] = {}
    counts: dict[str, int] = {}
    for dur in results:
        for stage_id, sec in dur.items():
            total[stage_id] = total.get(stage_id, 0) + sec
            counts[stage_id] = counts.get(stage_id, 0) + 1

    average = {STAGE_DEAL_NAME_MAP.get(k, k): int(total[k] / counts[k]) for k in total}

    return {
        "sample_size": len(deals),
        "average_stage_duration": average,
        "period": {"from": date_from, "to": date_to},
    }
