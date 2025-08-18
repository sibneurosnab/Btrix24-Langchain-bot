# ---- Файл: app/bitrix_api_client/client.py ----
import logging
from typing import Any, Optional  # noqa: F401
from urllib.parse import urlparse

import httpx

from app.core.config import (
    BITRIX_CLIENT_ID,
    BITRIX_CLIENT_SECRET,
    BITRIX_DOMAIN,
    BITRIX_REFRESH_TOKEN,
    BITRIX_WEBHOOK_URL,
)
from app.lib.log_helpers import sanitize_for_logging
from app.mcp_tools.common_helpers import normalize_list_result

logger = logging.getLogger(__name__)


class BitrixAPIError(Exception):
    def __init__(self, msg: str, details: Optional[dict[str, Any]] = None):
        super().__init__(msg)
        self.details = details or {}


class BitrixAPIClient:
    """Работает как по webhook, так и через OAuth‑токен."""

    def __init__(self):
        # 1. определяем режим авторизации
        if BITRIX_WEBHOOK_URL:
            self.base_url = BITRIX_WEBHOOK_URL.rstrip("/")
            self.auth_mode = "webhook"
            self.token = None
            self.refresh_token = None
        else:
            # Нормализуем BITRIX_DOMAIN — допускаем варианты:
            #  • "a-prokat.bitrix24.ru"
            #  • "https://a-prokat.bitrix24.ru"
            #  • "https://a-prokat.bitrix24.ru/rest" (или со слешем в конце)
            domain_raw = (BITRIX_DOMAIN or "").strip()
            if domain_raw.startswith("http://") or domain_raw.startswith("https://"):
                parsed = urlparse(domain_raw)
                domain = (parsed.netloc or parsed.path).strip("/")
            else:
                domain = domain_raw.strip("/")
            # Убираем возможный суффикс "/rest" из домена
            if domain.endswith("/rest"):
                domain = domain[: -len("/rest")].strip("/")

            self.base_url = f"https://{domain}/rest"
            self.auth_mode = "oauth"
            self.token = None
            self.refresh_token = BITRIX_REFRESH_TOKEN
        self.http = httpx.AsyncClient()
        masked = self.base_url
        if "/rest/" in masked:
            # Маскируем хвост после /rest/ на случай, если url когда-либо будет включать креды
            masked = masked.split("/rest/", 1)[0] + "/rest/****/****"
        logger.info("BitrixAPIClient initialised for %s (%s)", masked, self.auth_mode)

    async def close(self):
        await self.http.aclose()

    async def refresh_oauth_token(self):
        logger.info("Refreshing Bitrix OAuth token...")
        refresh_data = {
            "grant_type": "refresh_token",
            "client_id": BITRIX_CLIENT_ID,
            "client_secret": BITRIX_CLIENT_SECRET,
            "refresh_token": self.refresh_token or BITRIX_REFRESH_TOKEN,
        }
        logger.debug(
            "OAuth refresh request data: %s", sanitize_for_logging(refresh_data)
        )
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(
                "https://oauth.bitrix.info/oauth/token/",
                data=refresh_data,
            )
            data = r.json()
            self.token = data["access_token"]
            if "refresh_token" in data:
                self.refresh_token = data["refresh_token"]
            logger.info("New access_token received.")

    async def _request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}/{method}.json"
        payload = params or {}
        if self.auth_mode == "oauth":
            payload = payload.copy()
            payload["auth"] = self.token

        logger.debug(
            "Bitrix API request: method=%s, payload=%s",
            method,
            sanitize_for_logging(payload),
        )
        try:
            r = await self.http.post(url, json=payload, timeout=20.0)
            r.raise_for_status()
            data: dict[str, Any] = r.json()
            if "error" in data:
                if data.get("error") in (
                    "expired_token",
                    "INVALID_TOKEN",
                    "expired_auth_token",
                ):
                    logger.warning("Token expired, refreshing...")
                    await self.refresh_oauth_token()
                    payload["auth"] = self.token
                    r = await self.http.post(url, json=payload, timeout=20.0)
                    r.raise_for_status()
                    data = r.json()
                    if "error" in data:
                        raise BitrixAPIError(
                            data.get("error_description", "Bitrix24 error"), data
                        )
                else:
                    raise BitrixAPIError(
                        data.get("error_description", "Bitrix24 error"), data
                    )
            return data
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 401:
                logger.warning("HTTP 401, refreshing token...")
                await self.refresh_oauth_token()
                payload["auth"] = self.token
                r = await self.http.post(url, json=payload, timeout=20.0)
                r.raise_for_status()
                data = r.json()
                if "error" in data:
                    raise BitrixAPIError(
                        data.get("error_description", "Bitrix24 error"), data
                    )
                return data
            raise

    # ───────────────────────────────────── high-level
    async def call_api(
        self,
        method: str,
        params: Optional[dict[str, Any]] = None,
        *,
        fetch_all: bool = False,
        count_items_only: bool = False,
        group_by: Optional[str] = None,
        max_pages: int = 50,
    ):
        params = params or {}

        # --- режим подсчёта ---
        if count_items_only:
            if group_by:
                items: list[dict[str, Any]] = []
                start = 0
                for _ in range(max_pages):
                    data = await self._request(method, {**params, "start": start})
                    part = data.get("result", [])
                    if not part:
                        break
                    items.extend(part if isinstance(part, list) else [part])
                    next_start = data.get("next")
                    if next_start is None:
                        break
                    start = next_start
                counts: dict[Any, int] = {}
                for it in items:
                    key = it.get(group_by)
                    counts[key] = counts.get(key, 0) + 1
                return counts
            data = await self._request(method, params)
            return data.get("total", 0)

        # --- одиночный вызов ---
        if not fetch_all:
            data = await self._request(method, params)
            return normalize_list_result(data)

        # --- пагинация ---
        all_items: list[dict[str, Any]] = []
        start = 0
        for _ in range(max_pages):
            data = await self._request(method, {**params, "start": start})
            part = normalize_list_result(data)
            all_items.extend(part)
            next_start = data.get("next")
            if next_start is None:
                break
            start = next_start
        return all_items
