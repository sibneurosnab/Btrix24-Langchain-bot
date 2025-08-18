# 05. API и примеры

Сервер реализует JSON‑RPC 2.0 поверх HTTP. Базовый URL - `/`. Доступны два метода:

- `tools/list` - получить список инструментов (имя, описание, сигнатура входа/выхода).
- `tools/call` - вызвать инструмент по имени с аргументами.

## Примеры (curl)

Список инструментов:

```bash
curl -s -X POST http://localhost:8000/ \
 -H 'Content-Type: application/json' \
 -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'
```

Вызов: детали сделки

```bash
curl -s -X POST http://localhost:8000/ \
 -H 'Content-Type: application/json' \
 -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"get_deal_details","arguments":{"deal_id":5300}}}'
```

Вызов: звонки сделки (с транскрипцией при OAuth)

```bash
curl -s -X POST http://localhost:8000/ \
 -H 'Content-Type: application/json' \
 -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"analyze_deal_call","arguments":{"deal_id":5324,"with_transcript":true}}}'
```

Вызов: WhatsApp/Telegram диалог для сделки

```bash
curl -s -X POST http://localhost:8000/ \
 -H 'Content-Type: application/json' \
 -d '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"format_whatsapp_dialogue","arguments":{"entity_id":5316,"entity_type":"deal"}}}'
```

Вызов: глубокий анализ сделки

```bash
curl -s -X POST http://localhost:8000/ \
 -H 'Content-Type: application/json' \
 -d '{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"deep_deal_analysis","arguments":{"deal_id":5324}}}'
```

Вызов: глубокий анализ лида

```bash
curl -s -X POST http://localhost:8000/ \
 -H 'Content-Type: application/json' \
 -d '{"jsonrpc":"2.0","id":6,"method":"tools/call","params":{"name":"deep_lead_analysis","arguments":{"lead_id":1234}}}'
```

Вызов: воронка сделок по стадиям

```bash
curl -s -X POST http://localhost:8000/ \
 -H 'Content-Type: application/json' \
 -d '{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":"get_sales_funnel_deals","arguments":{"pipeline_id":"2","date_from":"2025-06-01","date_to":"2025-06-30"}}}'
```

## Ответы об ошибках

- Ошибки Bitrix24 пробрасываются как `error` в JSON‑RPC, дополнительно логируются.
- При отсутствии конфигурации Bitrix - сервер не стартует (см. 04. Конфигурация).


