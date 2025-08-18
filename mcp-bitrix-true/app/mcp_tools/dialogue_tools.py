# ---- Файл: app/mcp_tools/dialogue_tools.py ----
"""
Форматирование переписки WhatsApp / Telegram и отделение заметок.
"""
import logging
import re
from typing import Any  # noqa: F401

from app import services
from app.app_entry import app
from app.core.config import BITRIX_ENTITY_TYPE_DEAL, BITRIX_ENTITY_TYPE_LEAD
from app.mcp_tools.common_helpers import clean_comment_text

logger = logging.getLogger(__name__)

WA_TG_RE = re.compile(r"\[(whatsapp|telegram)\b", flags=re.IGNORECASE)
WAZZUP_IMG_RE = re.compile(r"\[img.*?wazzup24.*?whatsapp\.png.*?\]", re.IGNORECASE)
SPEAKER_PREFIX_RE = re.compile(r"^(.*?):\s*")


@app.tool(
    "format_whatsapp_dialogue",
    description="Диалог WhatsApp / Telegram + заметки (сделка или лид)",
)
async def format_whatsapp_dialogue(
    entity_id: int,
    entity_type: str = "deal",  # "deal" | "lead"
) -> dict[str, Any]:
    """Возвращает очищенный WhatsApp / Telegram диалог и заметки.

    entity_type:
        • "deal" – BITRIX_ENTITY_TYPE_DEAL, ключи *deal_dialogue* / *deal_notes*
        • "lead" – BITRIX_ENTITY_TYPE_LEAD, ключи *lead_dialogue* / *lead_notes*
    """

    client = services.bitrix_client
    if client is None:
        raise RuntimeError("Bitrix client is not initialized")

    if entity_type not in {"deal", "lead"}:
        raise ValueError(f"Unsupported entity_type: {entity_type}")

    bx_entity = (
        BITRIX_ENTITY_TYPE_DEAL if entity_type == "deal" else BITRIX_ENTITY_TYPE_LEAD
    )

    logger.info("Formatting WA/TG dialogue for %s %d", entity_type.upper(), entity_id)

    raw_comments = await client.call_api(
        "crm.timeline.comment.list",
        {
            "filter": {"ENTITY_ID": entity_id, "ENTITY_TYPE": bx_entity},
            "order": {"CREATED": "ASC"},
            "select": ["COMMENT", "CREATED"],
        },
        fetch_all=True,
    )

    dialogue: list[dict[str, Any]] = []
    notes: list[str] = []

    if isinstance(raw_comments, list):
        for item in raw_comments:
            text_raw = item.get("COMMENT", "") if isinstance(item, dict) else ""
            if not text_raw:
                continue
            created = item.get("CREATED") if isinstance(item, dict) else None

            if WAZZUP_IMG_RE.search(text_raw) or WA_TG_RE.search(text_raw):
                cleaned = WAZZUP_IMG_RE.sub("", text_raw).replace("&nbsp;", " ")
                cleaned = clean_comment_text(cleaned, remove_whatsapp_tag=True).strip()
                if cleaned:
                    dialogue.append({"text": cleaned, "time": created})
            else:
                cleaned_note = clean_comment_text(
                    text_raw, remove_whatsapp_tag=False
                ).strip()
                if cleaned_note:
                    notes.append(cleaned_note)

    logger.info(
        "%s dialogue ready – %d messages, %d notes",
        entity_type.upper(),
        len(dialogue),
        len(notes),
    )

    if entity_type == "deal":
        return {"deal_dialogue": dialogue, "deal_notes": notes}
    return {"lead_dialogue": dialogue, "lead_notes": notes}
