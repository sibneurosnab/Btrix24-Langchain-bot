# 08. Безопасность и логирование

## Логирование HTTP

- Middleware (`app/main.py`) логирует метод, путь, ограниченную версию тела POST (до 500 символов) и статус ответа.
- Заголовки маскируются (cookie и другие чувствительные ключи не выводятся дословно).

## Структурированные логи

- `app/lib/logging_config.py` включает структуру логов (JSON) с полями: `timestamp`, `level`, `logger`, `message`, `correlation_id` и опциональными метаданными (`deal_id`, `lead_id`, `operation`, `duration_ms`).
- Вспомогательные функции: `setup_logging`, `set_correlation_id`, `PerformanceContext` для измерений.

## Маскировка секретов

- `sanitize_for_logging` рекурсивно маскирует поля: `auth`, `token`, `password`, `secret`, `client_secret`, `api_key`, и т.п.
- `mask_url_tokens` скрывает токены в URL (включая Bitrix webhook вида `/rest/...`).

## Режимы авторизации и доступ к данным

- Webhook - простой доступ к REST, но без записей звонков.
- OAuth - расширенный доступ, авто‑обновление `access_token` при ошибках `expired_token`/`401`.

## SSE‑совместимость

- `GET /health` поддерживает `Accept: text/event-stream` и возвращает одно событие - удобно для клиентов, ожидающих потоковую инициализацию.


