# ---- Файл: app/services.py ----
"""
Singleton-контейнер: здесь хранится общий BitrixAPIClient.
Импортируется из main.py и из всех tools.
"""
from typing import Optional

from app.bitrix_api_client.client import BitrixAPIClient

bitrix_client: Optional[BitrixAPIClient] = None

try:
    bitrix_client = BitrixAPIClient()
    if bitrix_client.auth_mode == "oauth" and not bitrix_client.token:
        print("BitrixAPIClient: требуется обновление токена при первом запросе")
    else:
        print("BitrixAPIClient: инициализирован (webhook)")
except Exception as e:
    print("FATAL: BitrixAPIClient init failed:", e)
    bitrix_client = None
