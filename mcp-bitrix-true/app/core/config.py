# ---- Файл: app/core/config.py ----
import sys

from app.core.settings import settings  # type: ignore

# ---- aliasы для обратной совместимости ----
BITRIX_WEBHOOK_URL = settings.BITRIX_WEBHOOK_URL
BITRIX_DOMAIN = settings.BITRIX_DOMAIN
BITRIX_CLIENT_ID = settings.BITRIX_CLIENT_ID
BITRIX_CLIENT_SECRET = settings.BITRIX_CLIENT_SECRET
BITRIX_REFRESH_TOKEN = settings.BITRIX_REFRESH_TOKEN
WHISPER_URL = settings.WHISPER_URL

# ─────────── настройки Bitrix API ───────────
BITRIX_API_PAGE_SIZE: int = settings.BITRIX_API_PAGE_SIZE

# ─────────── поля / константы ───────────
DEFAULT_DEAL_SELECT_FIELDS: list[str] = [
    "ID",
    "TITLE",
    "STAGE_ID",
    "OPPORTUNITY",
    "CURRENCY_ID",
    "ASSIGNED_BY_ID",
    "CONTACT_ID",
    "COMPANY_ID",
    "BEGINDATE",
    "CLOSEDATE",
    "DATE_CREATE",
    "DATE_MODIFY",
    "UF_*",
]
DEFAULT_DEAL_ACTIVITY_SELECT_FIELDS: list[str] = [
    "ID",
    "OWNER_ID",
    "OWNER_TYPE_ID",
    "PROVIDER_ID",
    "PROVIDER_TYPE_ID",
    "SUBJECT",
    "START_TIME",
    "END_TIME",
    "DEADLINE",
    "COMPLETED",
    "STATUS",
    "RESPONSIBLE_ID",
    "DESCRIPTION",
    "DIRECTION",
    "LOCATION",
    "SETTINGS",
    "ORIGIN_ID",
    "AUTHOR_ID",
    "BINDINGS",
]
DEFAULT_DEAL_COMMENT_SELECT_FIELDS: list[str] = [
    "ID",
    "COMMENT",
    "CREATED",
    "AUTHOR_ID",
    "USER_ID",
    "FILES",
    "BINDINGS",
]

DEFAULT_LEAD_SELECT_FIELDS: list[str] = [
    "ID",
    "TITLE",
    "NAME",
    "LAST_NAME",
    "SECOND_NAME",
    "COMPANY_TITLE",
    "POST",
    "ADDRESS",
    "STATUS_ID",
    "STATUS_DESCRIPTION",
    "SOURCE_ID",
    "SOURCE_DESCRIPTION",
    "ASSIGNED_BY_ID",
    "DATE_CREATE",
    "DATE_MODIFY",
    "OPENED",
    "OPPORTUNITY",
    "CURRENCY_ID",
    "COMMENTS",
    "UTM_SOURCE",
    "UTM_MEDIUM",
    "UTM_CAMPAIGN",
    "UTM_CONTENT",
    "UTM_TERM",
    "UF_*",
]
DEFAULT_LEAD_ACTIVITY_SELECT_FIELDS: list[str] = [
    "ID",
    "SUBJECT",
    "TYPE_ID",
    "PROVIDER_ID",
    "PROVIDER_TYPE_ID",
    "DIRECTION",
    "LOCATION",
    "START_TIME",
    "END_TIME",
    "DEADLINE",
    "COMPLETED",
    "STATUS",
    "RESPONSIBLE_ID",
    "DESCRIPTION",
    "RESULT_STATUS",
    "RESULT_SUM",
    "RESULT_CURRENCY_ID",
]
DEFAULT_LEAD_COMMENT_SELECT_FIELDS: list[str] = [
    "ID",
    "COMMENT",
    "CREATED",
    "AUTHOR_ID",
    "FILES",
]

BITRIX_OWNER_TYPE_LEAD: int = 1
BITRIX_OWNER_TYPE_DEAL: int = 2

BITRIX_ENTITY_TYPE_DEAL = "deal"
BITRIX_ENTITY_TYPE_LEAD = "lead"

BITRIX_STAGE_SEMANTIC_SUCCESS = "SUCCESS"
BITRIX_STAGE_SEMANTIC_FAILURE = "FAILURE"
BITRIX_STAGE_SEMANTIC_PROCESS = "PROCESS"
BITRIX_LEAD_SYSTEM_STATUS_CONVERTED = "CONVERTED"

# ─────────── человеко‑читаемые названия стадий ───────────
STAGE_DEAL_NAME_MAP: dict[str, str] = {
    "NEW": "Презентация и фин‑модель",
    "UC_E10BAK": "Второе касание/согласовать условия",
    "UC_L0D030": "Ожидает авто/денег",
    "UC_N6FFXA": "Оформить сделку",
    "UC_SEGEV5": "Получить оплату",
    "WON": "Успешно",
    "LOSE": "Потеряна",
}

STAGE_LEAD_NAME_MAP: dict[str, str] = {
    "NEW": "Поступил новый лид",
    "IN_PROCESS": "Взяли в работу",
    "JUNK": "Отказ",
    "CONVERTED": "Квалифицировали клиента",
}

if not BITRIX_WEBHOOK_URL and not (
    BITRIX_DOMAIN and BITRIX_CLIENT_ID and BITRIX_CLIENT_SECRET and BITRIX_REFRESH_TOKEN
):
    print(
        "FATAL: set BITRIX_WEBHOOK_URL  *или*  (BITRIX_DOMAIN + BITRIX_CLIENT_ID + BITRIX_CLIENT_SECRET + BITRIX_REFRESH_TOKEN)",
        file=sys.stderr,
    )
    sys.exit(1)
