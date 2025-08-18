# 03. Запуск (опционально, standalone)

Этот сервис обычно разворачивается как микросервис внутри общего стека. Раздел ниже - для автономного запуска и отладки при необходимости.

## Вариант A. Docker (prod‑образ)

1) Сборка prod‑образа:

```bash
docker build -f mcp-bitrix-true/Dockerfile -t mcp-bitrix-true:prod .
```

2) Создайте файл `.env` в `mcp-bitrix-true/` (см. 04. Конфигурация):

```env
BITRIX_WEBHOOK_URL=https://your-domain.bitrix24.ru/rest/1/webhook-key/
# или OAuth‑набор
# BITRIX_DOMAIN=...
# BITRIX_CLIENT_ID=...
# BITRIX_CLIENT_SECRET=...
# BITRIX_REFRESH_TOKEN=...
OPENAI_API_KEY=sk-...   # опционально
```

3) Запуск:

```bash
docker run --rm -p 8000:8000 --env-file mcp-bitrix-true/.env mcp-bitrix-true:prod
```

Проверка:

```bash
curl http://localhost:8000/health
```

## Вариант B. Docker (dev‑образ, для разработки)

```bash
docker build -f mcp-bitrix-true/Dockerfile.dev -t mcp-bitrix-true:dev .
docker run --rm -p 8000:8000 --env-file mcp-bitrix-true/.env mcp-bitrix-true:dev
```

## Вариант C. Локально (Python 3.12 - для отладки)

1) Установите зависимости:

```bash
cd mcp-bitrix-true
pip install -r requirements.txt
```

2) Создайте `.env` (см. 04. Конфигурация).

3) Запуск через Uvicorn:

```bash
uvicorn app.main:http_app --host 0.0.0.0 --port 8000 --proxy-headers
```

Или Python‑скрипт:

```bash
python -m app.main
```

## Health‑check и SSE

- `GET /health` - возвращает JSON `{status, service, tools}`.
- Если передать заголовок `Accept: text/event-stream`, вернётся одно SSE‑событие `data: {...}` (удобно для клиентов, ожидающих поток).

Подробные примеры API см. в 05_api_and_examples.md.


