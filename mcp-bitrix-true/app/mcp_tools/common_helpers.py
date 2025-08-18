# ---- Файл: app/mcp_tools/common_helpers.py ----
from __future__ import annotations

import json  # ⬅️ новый импорт
import logging
import re
from datetime import datetime, timezone
from typing import Any, Mapping, Optional  # noqa: F401

logger = logging.getLogger(__name__)


# ---------------------- UNIVERSAL UNWRAP / SAFE_LEN ----------------------
def unwrap(result: Any) -> Any:
    """Универсальная распаковка FastMCP‑ответа в чистый Python‑объект."""
    # ➊ FastMCP 2.10+: ToolResult / CallToolResult
    if hasattr(result, "structured_content"):
        sc = result.structured_content
        if sc is not None:
            return sc
        # structured_content == None → пробуем вытащить JSON из текста
        if hasattr(result, "content") and result.content:
            txt = getattr(result.content[0], "text", None)
            if isinstance(txt, str):
                try:
                    return json.loads(txt)
                except json.JSONDecodeError:
                    pass
    # ➋ FastMCP ≤ 2.9: TextContent
    if hasattr(result, "text"):
        try:
            return json.loads(result.text)
        except json.JSONDecodeError:
            return result.text
    # ➌ Уже обычный Python
    return result


def safe_len(obj: Any) -> int:
    """len() без TypeError."""
    if isinstance(obj, (list, tuple, set, dict)):
        return len(obj)
    return 1 if obj else 0


# ---------------------- DATE UTILS ----------------------
INPUT_DATETIME_FORMATS = [
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d",
    "%Y%m%d%H%M%S",
    "%Y%m%d",
]


def _parse_date(dt_str: str) -> Optional[datetime]:
    # attempt ISO 8601 first (handles timezone offsets and 'Z')
    try:
        return datetime.fromisoformat(dt_str)
    except ValueError:
        try:
            dt_str_no_tz = re.sub(r"[+-]\d{2}:\d{2}$", "", dt_str)
            dt_str_no_tz = dt_str_no_tz.replace("Z", "")
            return datetime.fromisoformat(dt_str_no_tz)
        except ValueError:
            pass
    for fmt in INPUT_DATETIME_FORMATS:
        try:
            return datetime.strptime(dt_str, fmt)
        except ValueError:
            continue
    return None


def _fmt(dt: datetime, only_date: bool) -> str:
    return dt.strftime("%Y-%m-%d") if only_date else dt.strftime("%Y-%m-%dT%H:%M:%S")


def parse_datetime_to_bitrix_format(
    dt_str: Optional[str], *, is_date_only: bool = False
) -> Optional[str]:
    if not dt_str or not isinstance(dt_str, str):
        return None
    dt_obj = _parse_date(dt_str.strip())
    if not dt_obj:
        logger.warning("Не удалось распарсить дату '%s'", dt_str)
        return None
    return _fmt(dt_obj, is_date_only)


def build_date_range_filter(
    filter_dict: dict[str, Any],
    field_name: str,
    date_from: Optional[str],
    date_to: Optional[str],
    *,
    is_date_only: bool = False,
) -> None:
    """Заполняет filter_dict ключами '>=FIELD' / '<=FIELD' (in‑place)."""
    frm = parse_datetime_to_bitrix_format(date_from, is_date_only=is_date_only)
    to = parse_datetime_to_bitrix_format(date_to, is_date_only=is_date_only)
    if frm:
        filter_dict[f">={field_name}"] = frm
    if to:
        filter_dict[f"<={field_name}"] = to


# ---------------------- LIST / DICT UTILS ----------------------
def safe_get(data: Optional[dict], key: str | list[str], default=None):
    if data is None or not isinstance(data, Mapping):
        return default
    if isinstance(key, str):
        return data.get(key, default)
    cur = data
    for k in key:
        if not isinstance(cur, Mapping) or k not in cur:
            return default
        cur = cur[k]
    return cur


def get_selected_fields(
    user_select: Optional[list[str]], default: list[str]
) -> list[str]:
    if isinstance(user_select, list) and user_select:
        return ["*"] if "*" in user_select else user_select
    return default


def normalize_list_result(resp: dict[str, Any]) -> list[Any]:
    """Преобразует result Bitrix .list в список (учитывает варианты)."""
    if not resp:
        return []
    res = resp.get("result")
    if res is None:
        return []
    if isinstance(res, list):
        return res
    for key in ("items", "values", "value"):
        if key in res and isinstance(res[key], list):
            return res[key]
    return [res]


def remove_empty_uf_fields(data: dict[str, Any]) -> dict[str, Any]:
    """Удаляет пустые UF_CRM_* поля из словаря."""
    if not isinstance(data, dict):
        return data
    cleaned_data = {}
    for k, v in data.items():
        if k.startswith("UF_CRM_") and (
            v == "" or v is None or (isinstance(v, list) and not v)
        ):
            continue
        cleaned_data[k] = v
    return cleaned_data


def clean_deal_data(data: dict[str, Any]) -> dict[str, Any]:
    """Очищает данные сделки от null, '0', пустых строк и ненужных полей."""
    if not isinstance(data, dict):
        return data
    fields_to_remove = {
        "TYPE_ID",
        "CURRENCY_ID",
        "IS_MANUAL_OPPORTUNITY",
        "LEAD_ID",
        "COMPANY_ID",
        "QUOTE_ID",
        "MODIFY_BY_ID",
        "CATEGORY_ID",
    }
    cleaned_data = {}
    for k, v in data.items():
        if (
            k in fields_to_remove
            or v is None
            or v == "0"
            or (isinstance(v, str) and v.strip() == "")
            or (
                k.startswith("UF_CRM_")
                and (v == "" or v is None or (isinstance(v, list) and not v))
            )
        ):
            continue
        cleaned_data[k] = v
    return cleaned_data


def clean_call_data(call: dict[str, Any]) -> dict[str, Any]:
    """Очищает данные звонка от пустых полей."""
    if not isinstance(call, dict):
        return call
    cleaned_call = {}
    for k, v in call.items():
        if k == "description" and (v is None or v == ""):
            continue
        if k in ("file_id", "download_url", "subject"):
            continue
        cleaned_call[k] = v
    return cleaned_call


def clean_lead_data(data: dict[str, Any]) -> dict[str, Any]:
    """Очищает данные лида от ненужных полей."""
    if not isinstance(data, dict):
        return data
    fields_to_remove = {
        "TYPE_ID",
        "CURRENCY_ID",
        "IS_MANUAL_OPPORTUNITY",
        "LEAD_ID",
        "COMPANY_ID",
        "QUOTE_ID",
        "MODIFY_BY_ID",
        "CATEGORY_ID",
        "IS_RETURN_CUSTOMER",
        "MOVED_BY_ID",
        "MOVED_TIME",
        "STATUS_SEMANTIC_ID",
    }
    cleaned_data = {}
    for k, v in data.items():
        if (
            k in fields_to_remove
            or v is None
            or v == "0"
            or (isinstance(v, str) and v.strip() == "")
            or (k.startswith("UTM_") and (v is None or v == ""))
            or (
                k.startswith("UF_CRM_")
                and (v == "" or v is None or (isinstance(v, list) and not v))
            )
            or k.startswith("HAS_")
        ):
            continue
        if k == "PHONE" and isinstance(v, list):
            phone_values = [
                p["VALUE"] for p in v if isinstance(p, dict) and "VALUE" in p
            ]
            if phone_values:
                cleaned_data[k] = phone_values
            continue
        cleaned_data[k] = v
    return cleaned_data


# ---------------------- TEXT CLEANUP / WHATSAPP & TELEGRAM ----------------------
def clean_comment_text(text: str, *, remove_whatsapp_tag: bool = True) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"&[a-z0-9#]+;|\xa0", "", text, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"https?://[^\s]+whatsapp\.png|\[img.*?\]|\[IMG.*?\]",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"Изображение", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"\[url=[^\]]+]([^[]*?)\[/url]", r"\1", cleaned, flags=re.IGNORECASE
    )
    if remove_whatsapp_tag:
        cleaned = re.sub(
            r"\[/?(whatsapp|telegram)[^\]]*]", "", cleaned, flags=re.IGNORECASE
        )
    cleaned = re.sub(
        r"^(Телефон|Phone):\s*(\+?\d[\d\s\(\)-]*:)?\s*",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"^\s*\+?\d[\d\s\(\)-]*:\s*", "", cleaned)
    cleaned = re.sub(r":\w+?:", "", cleaned)
    cleaned = re.sub(r"\[[^\]]+]", "", cleaned)
    cleaned = re.sub(r"[^\w\s.,!?;:()\"'#№%-]", "", cleaned)
    return cleaned.strip()


def calculate_duration(start: Optional[str], end: Optional[str]) -> Optional[int]:
    if not start or not end:
        return None
    try:
        return int(
            (
                datetime.fromisoformat(end) - datetime.fromisoformat(start)
            ).total_seconds()
        )
    except Exception:
        return None


# ---------------------- STAGE UTILS ----------------------
def compute_stage_durations(
    stage_history: Any, *, closing_dt: Optional[str] = None
) -> dict[str, int]:
    """Возвращает {stage_id: seconds_in_stage}."""
    if isinstance(stage_history, dict) and "items" in stage_history:
        stage_history = stage_history["items"]

    durations: dict[str, int] = {}
    if not isinstance(stage_history, list) or not stage_history:
        return durations

    history = stage_history.copy()
    history.append(
        {
            "STAGE_ID": history[-1]["STAGE_ID"],
            "CREATED_TIME": closing_dt or datetime.now(timezone.utc).isoformat(),
        }
    )

    for prev, nxt in zip(history, history[1:]):
        try:
            t0 = datetime.fromisoformat(prev["CREATED_TIME"])
            t1 = datetime.fromisoformat(nxt["CREATED_TIME"])
            delta = int((t1 - t0).total_seconds())
        except Exception:
            delta = 0
        stage_id = prev["STAGE_ID"]
        durations[stage_id] = durations.get(stage_id, 0) + max(delta, 0)
    return durations
