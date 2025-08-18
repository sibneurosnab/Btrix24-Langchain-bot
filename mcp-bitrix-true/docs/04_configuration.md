# 04. Конфигурация (.env)

Настройки считываются через Pydantic Settings (`app/core/settings.py`). Минимум - выбрать один режим доступа к Bitrix24: Webhook или OAuth.

## Переменные окружения

| Переменная | Обязательно | Пример | Назначение |
|------------|-------------|--------|------------|
| `BITRIX_WEBHOOK_URL` | 1 \|  | `https://b24-demo.bitrix24.ru/rest/99/XXXXXX` | Webhook‑доступ к Bitrix24 |
| `BITRIX_DOMAIN` |  | `domain.bitrix24.ru` | Домен портала (OAuth режим) |
| `BITRIX_CLIENT_ID` |  | `local.XXXX` | OAuth клиент |
| `BITRIX_CLIENT_SECRET` |  | `******` | OAuth секрет |
| `BITRIX_REFRESH_TOKEN` |  | `******` | OAuth refresh токен |
| `OPENAI_API_KEY` | нет | `sk-...` | Ключ для Whisper. Если не задан - транскрипция выключена |
| `OPENAI_WHISPER_MODEL` | нет | `whisper-1` | Модель Whisper |
| `MAX_PARALLEL_CALLS` | нет | `3` | Максимум параллельных задач транскрипции |
| `OPENAI_REQUEST_MIN_INTERVAL_SEC` | нет | `3.1` | Минимальный интервал между запросами к OpenAI |
| `LOG_LEVEL` | нет | `INFO` | Уровень логов |
| `LOG_FORMAT` | нет | `structured` | Формат логов: `structured` (JSON) или `simple` |
| `WHISPER_URL` | нет | `http://whisper-asr:9000/asr?output=txt` | Зарезервировано для альтернативного ASR‑сервиса |

Примечания:

- Либо `BITRIX_WEBHOOK_URL`, либо комплект OAuth‑переменных. Если не задано ни то, ни другое - сервер завершится с ошибкой (см. `app/core/config.py`).
- В режиме webhook записи звонков недоступны - это ограничение Bitrix24. Поле `transcript` будет содержать строку‑заглушку.
- Клиент нормализует `BITRIX_DOMAIN`: допустимы варианты с протоколом и суффиксом `/rest`.

## Пример `.env`

```env
BITRIX_WEBHOOK_URL=https://your-domain.bitrix24.ru/rest/1/webhook-key/
OPENAI_API_KEY=sk-...
LOG_LEVEL=INFO
LOG_FORMAT=structured
```

Или OAuth‑вариант:

```env
BITRIX_DOMAIN=your-domain.bitrix24.ru
BITRIX_CLIENT_ID=your_client_id
BITRIX_CLIENT_SECRET=your_client_secret
BITRIX_REFRESH_TOKEN=your_refresh_token
OPENAI_API_KEY=sk-...
```


