"""
Этот модуль содержит вспомогательные функции, специфичные для работы с API Bitrix24.
"""

from __future__ import annotations

import base64
import logging
from typing import Any, Optional, cast

import httpx

from app import services
from app.lib.bitrix_types import FileInfo

logger = logging.getLogger(__name__)

# Общий httpx клиент можно будет вынести в services, пока создаём локально fallback
_shared_client: Optional[httpx.AsyncClient] = None


def _get_client() -> httpx.AsyncClient:
    global _shared_client
    if _shared_client is None:
        _shared_client = httpx.AsyncClient(timeout=120.0)
    return _shared_client


def extract_file_id(source: Any) -> Optional[str]:
    """Возвращает ``file_id`` из разных источников.

    Поддерживаются два варианта входных данных (оба встречаются в Bitrix API):

    1. Список словарей – значение поля ``FILES`` из объектов активности.
       Берётся ID первого файла.
    2. Строка-URL вида ``/bitrix/tools/disk/focus.php?objectId=<id>&...`` –
       из него извлекается значение параметра ``objectId``.
    """

    # 1) Список файлов формы FILES (обычно list[dict])
    if isinstance(source, list) and source:
        file0 = cast(FileInfo, source[0])
        raw_id = file0.get("id") or file0.get("ID")
        return str(raw_id) if raw_id is not None else None

    # 2) Строка-URL «fileShow»
    if isinstance(source, str):
        if "objectId=" in source:
            return source.split("objectId=")[1].split("&")[0]
        return None

    # Неизвестный формат
    return None


async def get_download_url(file_id: str | int) -> Optional[str]:
    """Возвращает ссылку для скачивания файла по его **ID**.

    Алгоритм:
    1. Пытаемся получить приватный ``DOWNLOAD_URL`` через ``disk.file.get``.
       Этот вариант подходит, если у пользователя есть доступ к файлу.
    2. Если не получилось – пробуем запросить публичную ссылку через
       ``disk.file.getPublicLink``.
    """

    # --- Шаг 1: disk.file.get (приватная ссылка) -----------------------------
    try:
        assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
        client = services.bitrix_client

        file_response = await client.call_api("disk.file.get", {"id": str(file_id)})

        if isinstance(file_response, list) and file_response:
            file_obj = cast(FileInfo, file_response[0])
        elif isinstance(file_response, dict):
            file_obj = cast(FileInfo, file_response)
        else:
            file_obj = None

        if file_obj:
            download_url = file_obj.get("DOWNLOAD_URL") or file_obj.get("result", {}).get(  # type: ignore[arg-type]
                "DOWNLOAD_URL"
            )
            if download_url:
                return download_url
    except Exception as exc:  # pragma: no cover – логируем, продолжаем fallback
        logger.debug("disk.file.get failed for %s: %s", file_id, exc)

    # --- Шаг 2: disk.file.getPublicLink (публичная ссылка) -------------------
    try:
        assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
        client = services.bitrix_client
        res = await client.call_api("disk.file.getPublicLink", {"fileId": str(file_id)})
        if isinstance(res, dict):
            public_link = res.get("result")
            if public_link:
                return public_link  # type: ignore[return-value]
    except Exception as exc:  # pragma: no cover
        logger.warning("disk.file.getPublicLink failed for %s: %s", file_id, exc)

    return None


async def get_upload_url(file_name: str) -> str:
    """Получает URL для загрузки файла на диск Битрикс."""
    assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
    client = services.bitrix_client
    res = await client.call_api(
        "disk.storage.uploadfile", {"id": 6, "file": {"name": file_name}}
    )
    return res["result"]["uploadUrl"]


async def upload_file_by_url(
    download_url: str, file_name: str, target_folder_id: int
) -> FileInfo:
    """Загружает файл по URL на диск Битрикс."""
    # Скачиваем файл асинхронно
    async with httpx.AsyncClient(follow_redirects=True, timeout=120.0) as ac:
        r = await ac.get(download_url)
        r.raise_for_status()
        content_bytes = r.content

    # В Bitrix API fileContent ожидает массив [имя_файла, base64_содержимое]
    b64_content = base64.b64encode(content_bytes).decode("utf-8")

    assert services.bitrix_client is not None, "BitrixAPIClient не инициализирован"
    client = services.bitrix_client

    res = await client.call_api(
        "disk.folder.uploadfile",
        {
            "id": target_folder_id,
            "data": {"NAME": file_name},
            "fileContent": [file_name, b64_content],
        },
    )
    # file_info = res["result"]["result"]
    return FileInfo(
        id=res["result"]["ID"],
        name=res["result"]["NAME"],
        download_url=res["result"]["DOWNLOAD_URL"],
    )
