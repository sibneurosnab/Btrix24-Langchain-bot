# 09. Модели данных и вспомогательные функции

## Модели/типы

- `app/lib/bitrix_types.py`
  - `FileInfo` - минимальный `TypedDict` для описания файла записи звонка (ID, DOWNLOAD_URL).

## Настройки

- `app/core/settings.py` - все переменные окружения (Pydantic Settings). Предоставляет доступ через `settings` singleton.
- `app/core/config.py` - алиасы и дефолтные наборы полей (`DEFAULT_*_SELECT_FIELDS`), константы `BITRIX_OWNER_TYPE_*`, маппинги читабельных стадий.

## Вспомогательные функции (`app/mcp_tools/common_helpers.py`)

- Парсинг дат: `parse_datetime_to_bitrix_format`, `build_date_range_filter`.
- Утилиты списков/словарей: `normalize_list_result`, `safe_get`, `get_selected_fields`, `safe_len`.
- Очистка данных: `clean_deal_data`, `clean_lead_data`, `clean_call_data`, `remove_empty_uf_fields`, `clean_comment_text`.
- Метрики стадий: `compute_stage_durations` - считает время в секундах по истории стадий.
- Прочее: `unwrap` - извлекает полезные данные из результатов FastMCP (совместимость 2.9–2.10).

## Хелперы Bitrix (`app/lib/bitrix_helpers.py`)

- `extract_file_id` - достаёт `file_id` из разных источников (`FILES` или `fileShow` URL).
- `get_download_url` - пытается получить приватный `DOWNLOAD_URL` через `disk.file.get`, иначе публичную ссылку через `disk.file.getPublicLink`.
- `upload_file_by_url` - скачивает по стороннему URL и загружает файл в указанный каталог Битрикс.

## Логирование и безопасность

- `app/lib/log_helpers.py` - маскировка секретов в JSON/URL (для безопасного логирования).
- `app/lib/logging_config.py` - структурированные логи, correlation‑id, замер производительности.


