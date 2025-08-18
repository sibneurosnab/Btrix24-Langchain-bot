# ---- Файл: app/mcp_tools/call_tools.py ----
"""
Инструменты, связанные со звонками и их расшифровкой.
"""
import asyncio
import io  # для BytesIO чтобы замерять длительность mp3

# Добавил json для парсинга verbose_json ответа
import json
import logging
from typing import Any, Optional  # noqa: F401

import httpx
from mutagen.mp3 import MP3  # требуется пакет mutagen

from app import services
from app.app_entry import app
from app.core.settings import settings  # type: ignore
from app.lib.bitrix_helpers import extract_file_id, get_download_url
from app.lib.log_helpers import mask_url_tokens, sanitize_for_logging
from app.mcp_tools.common_helpers import calculate_duration, clean_call_data

logger = logging.getLogger(__name__)

OPENAI_API_KEY = settings.OPENAI_API_KEY
OPENAI_WHISPER_MODEL = settings.OPENAI_WHISPER_MODEL

# Сообщение для режима webhook (без OAuth)
WEBHOOK_CALLS_MESSAGE = "Звонки недоступны при Webhook, только Oauth"

# ———— Глобальный rate-limit ————
_LAST_OPENAI_AT: float = 0.0
_OPENAI_LOCK: asyncio.Lock = asyncio.Lock()

# ------------------- NEW: минимальная длительность звонка для транскрибации -------------------
# Звонки короче этого порога не отправляются в OpenAI Whisper, вместо расшифровки
# в поле «transcript» будет записано «too short».
MIN_TRANSCRIBE_DURATION_SEC = 20


# ———————————————————————————————————————————————————
@app.tool("analyze_deal_call", description="Получить звонки сделки + транскрипт")
async def analyze_deal_call(
    deal_id: int,
    with_transcript: bool = True,
) -> dict[str, Any]:
    """
    1. Получаем звонки привязанные к сделке
    2. Получаем лид связанный со сделкой и его звонки
    3. Для каждого звонка получаем детали и файлы записи
    4. (опц.) скачиваем и отправляем в Whisper → transcript
    """
    assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
    client = services.bitrix_client

    logger.info(
        "Analyzing calls for deal %d (with_transcript=%s)", deal_id, with_transcript
    )

    # Определяем режим авторизации (oauth/webhook)
    oauth_mode = getattr(client, "auth_mode", None) == "oauth"

    # Получаем детали сделки
    deal_response = await client.call_api("crm.deal.get", {"id": deal_id})

    # Обрабатываем результат (может быть список или словарь)
    if isinstance(deal_response, list) and len(deal_response) > 0:
        deal = deal_response[0]
    elif isinstance(deal_response, dict):
        deal = deal_response
    else:
        deal = deal_response

    contact_id = deal.get("CONTACT_ID") if isinstance(deal, dict) else None
    lead_id = deal.get("LEAD_ID") if isinstance(deal, dict) else None

    # Если есть LEAD_ID в сделке, то используем его
    # Если нет, то пробуем найти через CONTACT_ID
    if not lead_id and contact_id:
        leads_response = await client.call_api(
            "crm.lead.list",
            {
                "filter": {"CONTACT_ID": contact_id},
                "select": ["ID", "DATE_CREATE"],
                "order": {"DATE_CREATE": "DESC"},
                "start": 0,
            },
            fetch_all=False,
        )
        # Обрабатываем результат от leads_response
        if isinstance(leads_response, list):
            leads = leads_response
        elif isinstance(leads_response, dict) and "result" in leads_response:
            leads = leads_response["result"]
        else:
            leads = []

        if leads:
            lead_id = (
                leads[0].get("ID")
                if isinstance(leads, list) and isinstance(leads[0], dict)
                else None
            )

    all_activities: list[dict[str, Any]] = []

    # 1. Получаем звонки привязанные к сделке
    deal_calls = await client.call_api(
        "crm.activity.list",
        {
            "filter": {
                "OWNER_ID": deal_id,
                "OWNER_TYPE_ID": 2,
                "PROVIDER_ID": "VOXIMPLANT_CALL",
            },
            "select": [
                "ID",
                "SUBJECT",
                "START_TIME",
                "END_TIME",
                "RESPONSIBLE_ID",
                "DESCRIPTION",
            ],
            "order": {"START_TIME": "ASC"},
        },
        fetch_all=True,
    )

    # Обрабатываем результат от deal_calls
    if isinstance(deal_calls, list):
        deal_activities = deal_calls
    elif isinstance(deal_calls, dict) and "result" in deal_calls:
        deal_activities = deal_calls["result"]
    else:
        deal_activities = []

    # Гарантируем что deal_activities это список словарей
    if not isinstance(deal_activities, list):
        deal_activities = []

    all_activities.extend(deal_activities)
    logger.info("Found %d calls in deal %d", len(deal_activities), deal_id)

    # 2. Получаем звонки из лида (если есть)
    if lead_id:
        lead_calls = await client.call_api(
            "crm.activity.list",
            {
                "filter": {
                    "OWNER_ID": lead_id,
                    "OWNER_TYPE_ID": 1,
                    "PROVIDER_ID": "VOXIMPLANT_CALL",
                },
                "select": [
                    "ID",
                    "SUBJECT",
                    "START_TIME",
                    "END_TIME",
                    "RESPONSIBLE_ID",
                    "DESCRIPTION",
                ],
                "order": {"START_TIME": "ASC"},
            },
            fetch_all=True,
        )

        # Обрабатываем результат от lead_calls
        if isinstance(lead_calls, list):
            lead_activities = lead_calls
        elif isinstance(lead_calls, dict) and "result" in lead_calls:
            lead_activities = lead_calls["result"]
        else:
            lead_activities = []

        # Гарантируем что lead_activities это список словарей
        if not isinstance(lead_activities, list):
            lead_activities = []

        all_activities.extend(lead_activities)
        logger.info("Found %d calls in lead %d", len(lead_activities), int(lead_id))

    logger.info(
        "Total found %d call activities for deal %d", len(all_activities), deal_id
    )

    # ---- Параллельная обработка звонков --------------------------------------------------
    sem = asyncio.Semaphore(settings.MAX_PARALLEL_CALLS)

    async def process_call(act: dict[str, Any]) -> dict[str, Any]:
        """Обрабатываем один звонок, возвращаем dict с результатами."""
        async with sem:
            act_id = act.get("ID") if isinstance(act, dict) else None
            if not act_id:
                return {"error": "activity id missing", "raw": act}

            try:
                # Детали активности
                act_response = await client.call_api("crm.activity.get", {"id": act_id})
                if isinstance(act_response, list) and len(act_response) > 0:
                    act_full = act_response[0]
                elif isinstance(act_response, dict):
                    act_full = act_response
                else:
                    raise ValueError(
                        f"Unexpected response format: {type(act_response)}"
                    )

                # ---------------- вычисляем длительность звонка сразу ----------------
                # Пытаемся взять «чистую» длительность, если она есть в CALL_INFO
                duration_sec: Optional[int] = None
                try:
                    call_info_raw = act_full.get("CALL_INFO")
                    # Bitrix часто присылает JSON-строку. Пробуем распарсить.
                    if isinstance(call_info_raw, str):
                        try:
                            call_info = json.loads(call_info_raw)
                        except json.JSONDecodeError:
                            call_info = None
                    elif isinstance(call_info_raw, dict):
                        call_info = call_info_raw
                    else:
                        call_info = None

                    if isinstance(call_info, dict):
                        dur_val = (
                            call_info.get("DURATION")
                            or call_info.get("CALL_DURATION")
                            or call_info.get("duration")
                        )
                        if (
                            isinstance(dur_val, (int, float, str))
                            and str(dur_val).replace(".", "", 1).isdigit()
                        ):
                            duration_sec = int(float(dur_val))
                except Exception:
                    pass

                # Фолбэк – считаем по START/END, если чистое значение не найдено
                if duration_sec is None:
                    duration_sec = calculate_duration(
                        (
                            str(act_full.get("START_TIME"))
                            if act_full.get("START_TIME") is not None
                            else None
                        ),
                        (
                            str(act_full.get("END_TIME"))
                            if act_full.get("END_TIME") is not None
                            else None
                        ),
                    )

                file_id = extract_file_id(act_full.get("FILES"))
                download_url: Optional[str] = None
                # По умолчанию транскрипт отсутствует
                transcript: Optional[str] = None

                # В режиме webhook не пытаемся скачивать запись и явно указываем причину
                if not oauth_mode:
                    transcript = WEBHOOK_CALLS_MESSAGE
                else:
                    if file_id:
                        try:
                            download_url = await get_download_url(file_id)

                            logger.info(
                                "Call %s has recording file %s with download_url: %s",
                                act_id,
                                file_id,
                                bool(download_url),
                            )
                        except Exception as e:
                            logger.warning(
                                "Failed to fetch call recording %s: %s", file_id, e
                            )

                        # ------------------ Транскрипция (только если звонок достаточно длинный) ------------------
                        if with_transcript and download_url:
                            if (
                                duration_sec is not None
                                and duration_sec < MIN_TRANSCRIBE_DURATION_SEC
                            ):
                                transcript = "too short"
                                logger.info(
                                    "Skipping transcription for call %s – duration %s < %s sec",
                                    act_id,
                                    duration_sec,
                                    MIN_TRANSCRIBE_DURATION_SEC,
                                )
                            else:
                                logger.info(
                                    "Starting transcription for call %s (file %s)",
                                    act_id,
                                    file_id,
                                )
                                transcript = await _whisper_transcribe(
                                    download_url, client
                                )
                                if transcript:
                                    logger.info(
                                        "Transcription successful for call %s",
                                        act_id,
                                    )
                                else:
                                    logger.warning(
                                        "Transcription failed for call %s", act_id
                                    )
                    else:
                        logger.debug("Call activity %s has no recording", act_id)

                return clean_call_data(
                    {
                        "activity_id": act_id,
                        "subject": act_full.get("SUBJECT"),
                        "start_time": act_full.get("START_TIME"),
                        "end_time": act_full.get("END_TIME"),
                        "duration": duration_sec,
                        "responsible": act_full.get("RESPONSIBLE_ID"),
                        "description": act_full.get("DESCRIPTION"),
                        "file_id": file_id,
                        "download_url": (
                            f"/api/v1/download/{file_id}" if file_id else None
                        ),
                        "transcript": transcript,
                    }
                )
            except Exception as exc:
                logger.exception("Failed to process call %s: %s", act_id, exc)
                return {"activity_id": act_id, "error": str(exc)}

    tasks = [process_call(act) for act in all_activities]
    raw_results = await asyncio.gather(*tasks, return_exceptions=False)

    # отфильтруем None результаты (мало ли)
    results: list[dict[str, Any]] = [r for r in raw_results if isinstance(r, dict)]

    logger.info("Returning %d calls for deal %d", len(results), deal_id)
    return {"calls": results}


async def _whisper_transcribe(download_url: str, bitrix_client: Any) -> Optional[str]:
    """
    Скачиваем аудио и отправляем в OpenAI Whisper API.
    Возвращаем текст или None при ошибке.
    """
    global _LAST_OPENAI_AT

    if not OPENAI_API_KEY:
        logger.error("OPENAI_API_KEY not set")
        return None

    headers = {}
    # Добавляем заголовок авторизации, если доступен OAuth токен
    if getattr(bitrix_client, "token", None):
        headers["Authorization"] = f"Bearer {bitrix_client.token}"

    try:
        # Гарантируем минимальный интервал между запросами (для shared ключа)
        async with _OPENAI_LOCK:
            wait_for = settings.OPENAI_REQUEST_MIN_INTERVAL_SEC - (
                asyncio.get_event_loop().time() - _LAST_OPENAI_AT
            )
            if wait_for > 0:
                await asyncio.sleep(wait_for)

            _LAST_OPENAI_AT = asyncio.get_event_loop().time()

        # Скачиваем аудио файл — не выводим токен в логи
        masked_url = mask_url_tokens(download_url)
        logger.debug(
            "Downloading audio from: %s, headers: %s",
            masked_url,
            sanitize_for_logging(headers),
        )
        logger.info("Downloading audio file from Bitrix (URL masked)")
        async with httpx.AsyncClient() as ac:
            audio = await ac.get(download_url, headers=headers, timeout=120.0)
            audio.raise_for_status()
            audio_content = audio.content

        # ---- Определяем фактическую длительность файла ----------------------
        try:
            mp3 = MP3(io.BytesIO(audio_content))
            real_duration = int(mp3.info.length)
            logger.info("Real audio duration: %s sec", real_duration)
            if real_duration < MIN_TRANSCRIBE_DURATION_SEC:
                logger.info(
                    "Audio shorter than %s sec → skip transcription",
                    MIN_TRANSCRIBE_DURATION_SEC,
                )
                return "too short"
        except Exception as dur_exc:
            logger.warning("Failed to detect audio duration: %s", dur_exc)

        logger.info("Audio downloaded: %d bytes", len(audio_content))

        # Отправляем в OpenAI Whisper API
        openai_headers = {"Authorization": f"Bearer {OPENAI_API_KEY}"}

        files = {
            "file": ("audio.mp3", audio_content, "audio/mpeg"),
            "model": (None, OPENAI_WHISPER_MODEL),
            # Запрашиваем структурированный JSON с сегментами
            "response_format": (None, "verbose_json"),
            # Указываем язык исходного аудио (русский)
            "language": (None, "ru"),
        }

        logger.debug(
            "OpenAI Whisper request headers: %s", sanitize_for_logging(openai_headers)
        )
        logger.debug(
            "OpenAI Whisper request files: model=%s, response_format=%s, audio_size=%d",
            OPENAI_WHISPER_MODEL,
            "verbose_json (lang=ru)",
            len(audio_content),
        )
        logger.info("Sending to OpenAI Whisper API...")
        async with httpx.AsyncClient() as ac:
            resp = await ac.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers=openai_headers,
                files=files,
                timeout=300.0,
            )
            resp.raise_for_status()
            # Разбираем JSON и берём только сегменты
            try:
                result_json = resp.json()
            except json.JSONDecodeError:
                logger.error("Failed to decode Whisper JSON response")
                return None

            raw_segments = result_json.get("segments", [])
            # Оставляем только необходимые поля, чтобы не загружать LLM лишними цифрами
            segments = [
                {
                    "start": seg.get("start"),
                    "end": seg.get("end"),
                    "text": seg.get("text"),
                }
                for seg in raw_segments
                if isinstance(seg, dict) and "text" in seg
            ]
            logger.info("Whisper returned %d segments", len(segments))
            return segments

    except httpx.HTTPStatusError as e:
        logger.error(
            "OpenAI HTTP error %d: %s", e.response.status_code, e.response.text
        )
        return None
    except httpx.TimeoutException as e:
        logger.error("OpenAI timeout error: %s", e)
        return None
    except Exception as e:
        logger.error("OpenAI Whisper error: %s (%s)", e, type(e).__name__)
        return None


# ———————————————————————————————————————————————————
@app.tool("analyze_lead_call", description="Получить звонки лида + транскрипт")
async def analyze_lead_call(
    lead_id: int,
    with_transcript: bool = True,
) -> dict[str, Any]:
    """Возвращает список звонков, привязанных к ЛИДУ (OWNER_TYPE_ID = 1).

    Логика почти идентична `analyze_deal_call`, но без поиска сделки/лида.
    """
    assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
    client = services.bitrix_client

    logger.info(
        "Analyzing calls for lead %d (with_transcript=%s)", lead_id, with_transcript
    )

    # Определяем режим авторизации
    oauth_mode = getattr(client, "auth_mode", None) == "oauth"

    # 1. Получаем звонки OWNER_TYPE_ID = 1
    lead_calls = await client.call_api(
        "crm.activity.list",
        {
            "filter": {
                "OWNER_ID": lead_id,
                "OWNER_TYPE_ID": 1,
                "PROVIDER_ID": "VOXIMPLANT_CALL",
            },
            "select": [
                "ID",
                "SUBJECT",
                "START_TIME",
                "END_TIME",
                "RESPONSIBLE_ID",
                "DESCRIPTION",
            ],
            "order": {"START_TIME": "ASC"},
        },
        fetch_all=True,
    )

    activities: list[dict[str, Any]]
    if isinstance(lead_calls, list):
        activities = lead_calls
    elif isinstance(lead_calls, dict) and "result" in lead_calls:
        activities = (
            lead_calls["result"] if isinstance(lead_calls["result"], list) else []
        )
    else:
        activities = []

    logger.info("Found %d calls in lead %d", len(activities), lead_id)

    sem = asyncio.Semaphore(settings.MAX_PARALLEL_CALLS)

    async def process_call(act: dict[str, Any]) -> dict[str, Any]:
        async with sem:
            act_id = act.get("ID") if isinstance(act, dict) else None
            if not act_id:
                return {"error": "activity id missing", "raw": act}
            try:
                act_full_resp = await client.call_api(
                    "crm.activity.get", {"id": act_id}
                )
                if isinstance(act_full_resp, list) and act_full_resp:
                    act_full = act_full_resp[0]
                elif isinstance(act_full_resp, dict):
                    act_full = act_full_resp
                else:
                    raise ValueError("Unexpected response format")

                # --------------- вычисляем длительность звонка ---------------
                # Сначала пробуем взять из CALL_INFO.DURATION
                duration_sec: Optional[int] = None
                try:
                    call_info_raw = act_full.get("CALL_INFO")
                    if isinstance(call_info_raw, str):
                        try:
                            call_info = json.loads(call_info_raw)
                        except json.JSONDecodeError:
                            call_info = None
                    elif isinstance(call_info_raw, dict):
                        call_info = call_info_raw
                    else:
                        call_info = None

                    if isinstance(call_info, dict):
                        dur_val = (
                            call_info.get("DURATION")
                            or call_info.get("CALL_DURATION")
                            or call_info.get("duration")
                        )
                        if (
                            isinstance(dur_val, (int, float, str))
                            and str(dur_val).replace(".", "", 1).isdigit()
                        ):
                            duration_sec = int(float(dur_val))
                except Exception:
                    pass

                if duration_sec is None:
                    duration_sec = calculate_duration(
                        (
                            str(act_full.get("START_TIME"))
                            if act_full.get("START_TIME") is not None
                            else None
                        ),
                        (
                            str(act_full.get("END_TIME"))
                            if act_full.get("END_TIME") is not None
                            else None
                        ),
                    )

                file_id = extract_file_id(act_full.get("FILES"))
                download_url: Optional[str] = None
                transcript: Optional[str] = None

                if not oauth_mode:
                    transcript = WEBHOOK_CALLS_MESSAGE
                else:
                    if file_id:
                        try:
                            download_url = await get_download_url(file_id)
                        except Exception as exc:
                            logger.warning(
                                "Failed to fetch recording %s: %s", file_id, exc
                            )

                        if with_transcript and download_url:
                            if (
                                duration_sec is not None
                                and duration_sec < MIN_TRANSCRIBE_DURATION_SEC
                            ):
                                transcript = "too short"
                                logger.info(
                                    "Skipping transcription for lead call %s – duration %s < %s sec",
                                    act_id,
                                    duration_sec,
                                    MIN_TRANSCRIBE_DURATION_SEC,
                                )
                            else:
                                transcript = await _whisper_transcribe(
                                    download_url, client
                                )
                return clean_call_data(
                    {
                        "activity_id": act_id,
                        "subject": act_full.get("SUBJECT"),
                        "start_time": act_full.get("START_TIME"),
                        "end_time": act_full.get("END_TIME"),
                        "duration": duration_sec,
                        "responsible": act_full.get("RESPONSIBLE_ID"),
                        "description": act_full.get("DESCRIPTION"),
                        "file_id": file_id,
                        "download_url": (
                            f"/api/v1/download/{file_id}" if file_id else None
                        ),
                        "transcript": transcript,
                    }
                )
            except Exception as exc:
                logger.exception("Failed to process lead call %s: %s", act_id, exc)
                return {"activity_id": act_id, "error": str(exc)}

    tasks = [process_call(act) for act in activities]
    results = await asyncio.gather(*tasks, return_exceptions=False)
    calls: list[dict[str, Any]] = [r for r in results if isinstance(r, dict)]

    logger.info("Returning %d calls for lead %d", len(calls), lead_id)
    return {"calls": calls}
