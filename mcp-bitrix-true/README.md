# MCP‑Bitrix‑TRUE

> Сервер инструментов (tool-server) для работы с Bitrix24 и аналитики продаж. Построен на [FastMCP](https://github.com/datalatte-ai/fastmcp) ≥ 2.9, предоставляет HTTP-/JSON-RPC API для вызова готовых функций‑«кирпичиков» из LLM‑агентов (LangChain), no‑code платформ и любых клиентов.

---

## 1. Возможности

* ⚡ Выдаёт **чистые, нормализованные** данные: не нужно разбираться в неоднородном REST Bitrix24.
* 🤖 **AI-функции**: улучшенная транскрипция звонков. Bitrix зачастую **завышает** продолжительность (5–15 с превращаются в 35–50 с), поэтому мы теперь: ① скачиваем mp3, ② измеряем реальное время через **mutagen**, ③ пропускаем файлы короче 20 с. Экономит лимит OpenAI. Плюс метрики, анализ стадий.
* 🔗 Единый HTTP-эндпоинт (JSON-RPC 2.0) — легко интегрировать в n8n, LangChain, RAG-ботов.
* 🏎 Асинхронные запросы + семафор + глобальный rate-limit для OpenAI → высокая скорость и отсутствие 429.
* 📝 Структурированные логи + correlation ID — удобно дебажить (формат управляется `LOG_FORMAT`).
* 📡 SSE‑совместимый `/health`: при `Accept: text/event-stream` возвращает одно событие; основной API — HTTP/JSON‑RPC.
* 🐳 Две Docker-сборки: `Dockerfile` (prod) и `Dockerfile.dev` (dev + lint/tests).

---



## Документация

Полная документация: `mcp-bitrix-true/docs`.

**🚀 Начать с:** [`docs/00_present.md`](docs/00_present.md) — презентация возможностей (быстрый старт)

**📚 Оглавление:** [`docs/00_toc.md`](docs/00_toc.md) — рекомендуемый маршрут чтения

- **00_present.md** — Презентация возможностей (быстрый старт)
- **01_overview.md** — Обзор и ценность
- **02_architecture.md** — Архитектура системы
- **03_install_and_run.md** — Запуск и настройка
- **04_configuration.md** — Конфигурация (.env)
- **05_api_and_examples.md** — API и примеры JSON-RPC
- **06_tools_catalog.md** — Каталог инструментов
- **07_calls_and_transcription.md** — Звонки и транскрипция
- **08_security_and_logging.md** — Безопасность и логирование
- **09_data_model_and_helpers.md** — Модели данных и хелперы


---

## 3. Переменные окружения (`.env`)

| Переменная | Обязательно | Пример | Назначение |
|------------|-------------|--------|------------|
| `BITRIX_WEBHOOK_URL` | 1 \|  | `https://b24-demo.bitrix24.ru/rest/99/XXXXXX` | Webhook-доступ к Bitrix24 |
| **ИЛИ** `BITRIX_DOMAIN` + `BITRIX_CLIENT_ID` + `BITRIX_CLIENT_SECRET` + `BITRIX_REFRESH_TOKEN` | | | OAuth 2.0 доступ |
| `OPENAI_API_KEY` | нет | `sk-…` | Ключ для Whisper; если не задан — транскрипция отключится |
| `OPENAI_WHISPER_MODEL` | нет | `whisper-1` | Модель Whisper |
| `MIN_TRANSCRIBE_DURATION_SEC` | нет | `20` | Порог длины записи (сек). **Сейчас значение жёстко зашито** в коде, переменная зарезервирована на будущее; если её нет, используется 20 с. |
| `MAX_PARALLEL_CALLS` | нет | `3` | Одновременных задач транскрипции |
| `OPENAI_REQUEST_MIN_INTERVAL_SEC` | нет | `3.1` | Минимальный интервал между запросами к OpenAI |
| `LOG_LEVEL` | нет | `INFO` | Уровень логов (`DEBUG` / `INFO`) |
| `LOG_FORMAT` | нет | `structured` | Формат логов: `structured` (JSON) или `simple` |
| `WHISPER_URL` | нет | `http://whisper-asr:9000/asr?output=txt` | Зарезервировано для альтернативного ASR‑сервиса; по умолчанию используется OpenAI API |

*Пример* `.env`:

```env
BITRIX_WEBHOOK_URL=https://your-domain.bitrix24.ru/rest/1/webhook-key/

# Вариант 2: OAuth (если нет webhook) ТОЛЬКО В ЭТОМ ВАРИАНТЕ БУДЕТ РАБОТАТЬ ТРАНСКРИБАЦИЯ
BITRIX_DOMAIN=your-domain.bitrix24.ru
BITRIX_CLIENT_ID=your_client_id
BITRIX_CLIENT_SECRET=your_client_secret
BITRIX_REFRESH_TOKEN=your_refresh_token
```

Примечание по `BITRIX_DOMAIN`: допускаются варианты вида `a-prokat.bitrix24.ru`, `https://a-prokat.bitrix24.ru`, а также с суффиксом `/rest` — внутри клиент нормализует домен автоматически.

---

## 4. Архитектура (кратко)

```text
┌──────────────────────────┐        ┌──────────────────────────┐
│      Bitrix24 REST       │        │    OpenAI Whisper API    │
└─────────────▲────────────┘        └─────────────▲────────────┘
              │                                     │
              │ httpx (async)                       │ httpx (async)
┌─────────────┴────────────┐        ┌─────────────┴────────────┐
│ app/bitrix_api_client    │        │  app/mcp_tools/call_*    │
└─────────────▲────────────┘        └─────────────▲────────────┘
              │                                     │
┌─────────────┴────────────┐
│ fastmcp.app_entry / HTTP │  ← точка входа (FastMCP)
└─────────────▲────────────┘
              │
┌─────────────┴────────────┐
│   Клиент (LLM / n8n)     │
└──────────────────────────┘
```

Основные директории:

| Путь | Описание |
|------|----------|
| `app/bitrix_api_client` | Мини-обёртка над REST Bitrix24 (webhook / OAuth) |
| `app/mcp_tools/…` | Инструменты (functions): сделки, лиды, звонки, отчёты |
| `app/core/settings.py` | Pydantic 2 Settings: все переменные окружения |
| `app/services.py` | Singleton `BitrixAPIClient` для всего приложения |
| `docs/` | Расширенная дока (архитектура, dev-setup, FAQ) |

---

## 5. Краткий обзор инструментов

Полный список и параметры — в `docs/06_tools_catalog.md`. Ниже — ключевые инструменты:

| Инструмент | Назначение |
|-------------|------------|
| `get_deal_list` | Список сделок по фильтрам (даты, ответственный) |
| `get_lead_list` | Список лидов (дата создания/модификации, ответственный) |
| `analyze_deal_call` | Все звонки сделки **+ лида** с транскриптами (skip < 20 с) |
| `analyze_lead_call` | Звонки лида с транскриптами (skip < 20 с) |
| `deep_deal_analysis` | Комплексный отчёт по сделке **и связанному лиду** (детали, стадийная история, WA/TG диалог, звонки, задачи, метрики) |
| `deep_lead_analysis` | То же для лида (без сделки) |
| `get_stage_duration_stats` | Среднее время по стадиям для набора сделок |
| `get_sales_funnel_deals` | Воронка сделок по стадиям (pipeline/responsible/date‑range) |

---

## 6. Особенности работы со звонками и транскрипцией

* Загрузка аудиозаписей звонков и транскрипция доступны ТОЛЬКО при авторизации Bitrix через OAuth. В режиме webhook Bitrix не выдаёт доступ к файлам записей — это ограничение платформы.
* В режиме webhook инструменты `analyze_deal_call`/`analyze_lead_call` возвращают метаданные звонков (длительность, время, ответственный), а в поле `transcript` — строку:

  "Звонки недоступны при Webhook, только Oauth"

* В режиме OAuth сервис скачивает запись, измеряет её реальную длительность через `mutagen` и отправляет в OpenAI Whisper. Файлы короче `20 с` не транскрибируются (`transcript = "too short"`).

---

## 7. Быстрый старт

### 7.1 Запуск контейнера (локально)

```bash
# Сборка dev-образа (с тестовыми инструментами разработчика)
docker build -f mcp-bitrix-true/Dockerfile.dev -t mcp-bitrix-true:dev .

# Запуск
docker run --rm -p 8000:8000 --env-file mcp-bitrix-true/.env mcp-bitrix-true:dev
```

Сервер будет доступен по `http://localhost:8000`.

### 7.2 Проверка работоспособности

```bash
curl http://localhost:8000/health
```

Ожидаемый ответ:

```json
{
  "status": "ok",
  "service": "mcp-bitrix-true",
  "tools": ["get_deal_list", "deep_deal_analysis", …]
}
```

---

## 8. Безопасность и логи

* Логи HTTP‑middleware маскируют чувствительные заголовки (cookie, токены) и не влияют на ответы API.
* При необходимости детальных метрик используйте `LOG_LEVEL=DEBUG`. Формат логов настраивается `LOG_FORMAT` (`structured` JSON или `simple`).
* Для клиентов, работающих по SSE, `/health` поддерживает `Accept: text/event-stream` и возвращает одно событие `data: {...}`.

---

## 9. Совместимость версий

* MCP сервер: FastMCP HTTP transport, проверено с `langchain-mcp-adapters==0.1.8` и `mcp==1.10.1`.
* LLM/Whisper: OpenAI API, поддержка verbose_json сегментов, rate‑limit через настройки.
* Python: 3.12, httpx 0.28.1, uvicorn 0.34.3, starlette ≥ 0.27, mutagen 1.47.0.
