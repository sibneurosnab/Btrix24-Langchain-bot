# Внедрение и использование метрик производительности Bitrix24 LangChain‑бота

Документ описывает полный цикл работы с производственными метриками: от включения структурированных логов и сбора сырых данных до агрегирования, визуализации и генерации готового отчёта `LangChain_Bot_Performance_Report.md`. Информация актуальна и синхронизирована с исходниками `case-metrics/`.

## Цели

- Единый формат JSONL‑метрик в stdout для последующей агрегации.
- Измеряемые метрики: TTFT, TTLT, agent_step, steps_count, run_complete. Опционально: tool_call (latency по каждому инструменту MCP Bitrix24).
- Сегментация: сравнение «с инструментами» и «без инструментов» (по флагу `tools_used`).
- Автоматическое построение диаграмм и генерация отчёта на основе шаблона `case-metrics/report/LangChain_Bot_Performance_Report`.

---

## Быстрый старт (5 минут)

1. Установить зависимости:

```powershell
python -m pip install -r case-metrics/requirements.txt
```

1. Собрать логи в `case-metrics/data/raw/*.jsonl` (см. «Сбор данных» ниже). В репозитории есть пример файла `data/raw/2025-08-10_run_01.jsonl`.

1. Построить агрегаты и диаграммы (поддерживается фильтр по датам):

```powershell
python case-metrics/derive.py --date-from 2025-08-15 --date-to 2025-08-15
```

1. Сгенерировать отчёт:

```powershell
  python case-metrics/render_report.py --date-from 2025-08-15 --date-to 2025-08-15 --report-version v0.2 --env-desc "staging" --load-profile "manual 30 runs" --dataset-desc "ad-hoc" --anonymized
  
```

Готовый файл: `case-metrics/report/LangChain_Bot_Performance_Report.md`. Рядом лежат PNG диаграммы и CSV‑агрегаты.

---

## Схема логов (stdout → JSONL)

Общие поля:

- `ts`: ISO‑8601 UTC, момент логирования
- `level`: уровень лога (`INFO`/`DEBUG`/…)
- `logger`: имя логгера (например, `main`, `graph`)
- `message`: человекочитаемое сообщение
- `operation`: тип метрики, одно из: `TTFT`, `TTLT`, `agent_step`, `steps_count`, `run_complete`, `tool_call` (лог `token_usage` также доступен, но в отчёте не используется)
- `request_id`: идентификатор запроса (correlation id)
- `session_id`: id чат‑сессии
- `model_name`: имя модели LLM

Специфичные поля:

- `TTFT`: `duration_ms`
- `TTLT`: `duration_ms`
- `agent_step`: `duration_ms`, `step_index`
- `steps_count`: `steps`
- `run_complete`: `steps`, `tools_used`
- `token_usage` (опционально): `input_tokens`, `output_tokens`, `total_tokens`, `count_method` (`openai_usage` | `tiktoken_fallback`) — служебная статистика, в отчёте не используется
- `tool_call` (опционально): `tool`, `duration_ms`, `success`

Пример (анонимизировано):

```json
{"ts":"2025-08-01T10:00:00.123Z","level":"INFO","logger":"main","message":"TTFT","operation":"TTFT","request_id":"a1b2c3d4","session_id":"s-001","duration_ms":482,"model_name":"gpt-4o-mini"}
{"ts":"2025-08-01T10:00:00.800Z","level":"INFO","logger":"graph","message":"Tool call","operation":"tool_call","request_id":"a1b2c3d4","session_id":"s-001","tool":"mcp_bitrix_get_deal_list","duration_ms":320,"success":true,"model_name":"gpt-4o-mini"}
{"ts":"2025-08-01T10:00:01.950Z","level":"INFO","logger":"graph","message":"Agent step completed","operation":"agent_step","request_id":"a1b2c3d4","session_id":"s-001","step_index":1,"duration_ms":1540,"model_name":"gpt-4o-mini"}
{"ts":"2025-08-01T10:00:02.100Z","level":"INFO","logger":"main","message":"TTLT","operation":"TTLT","request_id":"a1b2c3d4","session_id":"s-001","duration_ms":2100,"model_name":"gpt-4o-mini"}
{"ts":"2025-08-01T10:00:02.110Z","level":"INFO","logger":"graph","message":"Steps per run","operation":"steps_count","request_id":"a1b2c3d4","session_id":"s-001","steps":1,"model_name":"gpt-4o-mini"}
{"ts":"2025-08-01T10:00:02.120Z","level":"INFO","logger":"graph","message":"Token usage","operation":"token_usage","request_id":"a1b2c3d4","session_id":"s-001","input_tokens":123,"output_tokens":45,"total_tokens":168,"count_method":"openai_usage","steps":1,"tools_used":false,"model_name":"gpt-4o-mini"}
{"ts":"2025-08-01T10:00:02.130Z","level":"INFO","logger":"graph","message":"Run complete","operation":"run_complete","request_id":"a1b2c3d4","session_id":"s-001","steps":1,"tools_used":false,"model_name":"gpt-4o-mini"}
```

Примечания:

- `ts` строго в UTC, ISO‑8601 (пример: `2025-08-01T12:34:56.789Z`).
- `tools_used=true`, если в рамках прогона был хотя бы один вызов инструмента (MCP Bitrix24). Флаг берётся из `token_usage`/`run_complete`.

---

## Где формируются метрики в коде

- TTFT/TTLT — внутри SSE‑эндпоинта `POST /api/chat` (события первого и последнего чанка ответа).
- agent_step/steps_count/token_usage/run_complete — внутри `run_graph` (LangGraph):
  - `agent_step` — от `on_chat_model_start` до `on_chat_model_end` (монотонные часы)
  - `steps_count` — суммарное число итераций LLM за прогон
  - `token_usage` — токен‑статистика (`openai_usage` либо `tiktoken_fallback`)
  - `run_complete` — завершение прогона (итоги, включая `tools_used`)
- Файлы (бэкенд): `langchain_bot/app/main.py`, `langchain_bot/app/graph.py`, `langchain_bot/app/logging_config.py`.

---

## Сбор данных (RAW JSONL)

Перед стартом:

- Переменные окружения бэкенда: `LOG_LEVEL=INFO`, `LOG_FORMAT=structured`.
- Убедитесь, что логи пишутся в stdout и содержат перечисленные `operation`.

Команды для Windows (PowerShell):

```powershell
docker compose logs -f --no-log-prefix langchain-bot |
  ForEach-Object { try { $_ | ConvertFrom-Json -ErrorAction Stop } catch { $null } } |
  Where-Object { $_ -and $_.operation } |
  ForEach-Object { $_ | ConvertTo-Json -Compress } |
  Out-File -Encoding utf8 -FilePath "case-metrics/data/raw/$(Get-Date -Format yyyy-MM-dd)_run_01.jsonl"
```

Команды для Linux/macOS (bash):

```bash
docker compose logs -f --no-log-prefix langchain-bot \
  | jq -rc 'try fromjson catch empty | select(.operation != null)' \
  > case-metrics/data/raw/$(date +%F)_run_01.jsonl
```

### Сценарий A/B: «с инструментами» и «без инструментов»

Рекомендуем собрать две серии прогонов раздельными файлами:

1. Серия «с инструментами» (например, 10/20/30 запусков) → `*_run_01.jsonl`.
   - Задавайте вопросы, которые гарантированно запускают MCP Bitrix: например, «Покажи сделки/лиды за период …», «Сделай сводку по воронке …», «Сумма сделок по менеджеру …».
1. Серия «без инструментов» (столько же запусков) → `*_run_02.jsonl`.
   - Задавайте справочные/концептуальные вопросы, на которые агент ответит без обращения к Bitrix, либо временно отключите маршрутизацию к MCP в конфиге.

Обе серии можно собирать в разные файлы в один день — `derive.py` агрегирует их совместно.

Критерий готовности RAW: в файле присутствуют записи с `operation ∈ {TTFT, TTLT, agent_step, steps_count, run_complete, token_usage}`.

---

## Агрегация и визуализация

Запуск:

```powershell
python case-metrics/derive.py
```

Результаты (CSV):

- `case-metrics/data/derived/runs_agg.csv` — срез по каждому `request_id`:
  - `ttft_ms`, `ttl_ms`, `steps`, `tools_used`, токены, `agent_step_p95_ms`, `model_name`.
- `case-metrics/data/derived/steps_all.csv` — все шаги агента со временем и штампом `ts`.
- `case-metrics/data/derived/runs_summary.csv` — p50/p95/p99 (TTFT, TTLT), общий p95/p99 по шагам, доля прогонов с инструментами.
- `case-metrics/data/derived/tool_calls.csv` — список вызовов инструментов (если включён `operation=tool_call`).
- `case-metrics/data/derived/tool_summary.csv` — сводка по инструментам (если есть `tool_call`).

Дополнительно формируется датасет запросов:

- `case-metrics/data/derived/dataset_prompts.jsonl` — строки вида `{ ts, request_id, session_id, model_name, prompt }`. Источник — структурированное событие логов `operation=user_prompt`, которое эмитирует сервис `langchain_bot` в момент получения запроса пользователя (см. `app/main.py`). Это позволяет однозначно воспроизводить тестовый датасет.

Диаграммы (PNG в `case-metrics/report/charts/`), строятся автоматически:

- `ttlt_dist.png` — распределение TTLT (мс)
- `ttft_by_segment.png` — сравнение TTFT «с инструментами» vs «без» (boxplot, отмечено среднее)
- `steps_hist.png` — гистограмма «шагов на прогон»
- `agent_step_p95_over_time.png` — p95 времени шага агента по датам

Примечания:

- Если данных недостаточно, соответствующие диаграммы/CSV могут не создаться — это ожидаемо.
- В текущей реализации `derive.py` предполагает по одному значению TTFT/TTLT на `request_id` (как в штатных логах). Для нестандартных логов используйте группировки (`min` для TTFT, `max` для TTLT) — пример есть ниже в минимальном скрипте.

---

## Генерация отчёта

Шаблон: `case-metrics/report/LangChain_Bot_Performance_Report` (Markdown с плейсхолдерами `{{...}}`).

Рендер:

```powershell
python case-metrics/render_report.py \
  --date-from 2025-08-10 \
  --date-to 2025-08-10 \
  --report-version v0.1 \
  --env-desc "staging, 2 vCPU, 8GB RAM" \
  --load-profile "manual 60 runs (30 with tools, 30 no tools)" \
  --dataset-desc "ad-hoc prompts" \
  --anonymized \
  --backend-commit <hash> \
  --frontend-commit <hash>
```

Выход: `case-metrics/report/LangChain_Bot_Performance_Report.md`.

Автоматически подставляются:

- Основные p50/p95/p99/p99.9 и max для TTFT/TTLT; p50/p95/p99/max по сырым шагам (`agent_step`).
- Показатели по сегментам («с инструментами»/«без»). p95 по шагам считается по всем сырым шагам сегмента (не «p95 от p95»).
- Часть описательных полей (модель, коммиты, описание среды/нагрузки — если переданы). Статус стриминга — автоопределение и человекочитаемый вид.

Рекомендуется вручную дополнить поля выводов: `ONE_SENTENCE_FINDING`, `INCIDENTS_SUMMARY`, `EXCLUSIONS`, `FINDING_1..3`, `NEXT_STEPS`.

---

## Интерпретация метрик

- **TTFT (Time To First Token):** от приёма запроса до отправки первого чанка SSE. Критично для UX.
- **TTLT (Time To Last Token):** полный e2e‑время ответа.
- **Agent step time:** длительность одной LLM‑итерации; pXX считаются по всем сырым шагам (избегаем «перцентиля от перцентиля»).
- **Steps per run:** показатель сложности задачи и/или числа обращений к инструментам.
- **Сегментация:** сравнение метрик между прогонами с инструментами vs без инструментов.

Практика чтения диаграмм:

- `TTFT by segment` (boxplot): ищем рост TTFT при включении инструментов.
- `TTLT distribution`: общий «профиль» задержек (толстые хвосты → источники нестабильности). Для наглядности добавлен ECDF.
- `Steps per run`: рост шагов часто коррелирует с TTLT.
- `Agent step p95 over time`: регрессии/улучшения по датам.

---

## Метрики инструментов (опционально)

Чтобы собрать latency по каждому инструменту, включите логи `operation=tool_call` на стороне MCP Bitrix24. Тогда `derive.py` создаст:

- `data/derived/tool_calls.csv` — все вызовы с полями `tool`, `duration_ms`, `success`.
- `data/derived/tool_summary.csv` — p50/p95/p99 и `success_rate` по каждому инструменту.

Это позволяет быстро найти «узкие места» в интеграциях.

---

## Стандарты, SLO и алёрты (по желанию)

- Примеры SLO: `TTFT p95 < 1200ms`, `TTLT p95 < 8000ms`, `agent_step p95 < 3000ms`.
- Организация наблюдения:
  - Ночной сбор логов → агрегация → выгрузка метрик в Grafana/Alertmanager.
  - Срабатывания по p95/порогам, уведомления в чат/почту.

---

## Ночной пайплайн (пример)

1) Сбор логов за сутки в `case-metrics/data/raw/<DATE>_run_*.jsonl`.
2) `python case-metrics/derive.py`.
3) `python case-metrics/render_report.py --report-version nightly-YYYYMMDD --date-from <DATE> --date-to <DATE> --env-desc <...> --load-profile <...> --dataset-desc <...> --anonymized`.
4) Публикация Markdown + PNG + CSV как артефактов CI или в хранилище.

---

## Структура артефактов

```bash
case-metrics/
  data/
    raw/        # JSONL сырые логи (TTFT/TTLT/steps/...)
    derived/    # CSV агрегаты (runs_agg.csv, steps_all.csv, runs_summary.csv, tool_calls.csv[, tool_summary.csv])
  report/
    charts/     # PNG диаграммы
    LangChain_Bot_Performance_Report  # шаблон отчёта (Markdown + {{плейсхолдеры}})
  LangChain_Bot_Performance_Report.md  # итоговый отчёт (создаётся скриптом рендера)
  METRICS_IMPLEMENTATION.md  # этот документ
  derive.py                  # агрегация данных и построение диаграмм
  render_report.py           # рендер шаблона отчёта
  requirements.txt           # зависимости (включая Jinja2 для рендера)
```

---

## Чек‑лист эксплуатации

- [ ] В окружении выставлено `LOG_FORMAT=structured`.
- [ ] В stdout присутствуют операции: `TTFT`, `TTLT`, `agent_step`, `steps_count`, `run_complete`, `token_usage` (и `tool_call` при необходимости).
- [ ] Сырые логи сохранены в `data/raw/*.jsonl`.
- [ ] Выполнен `python case-metrics/derive.py` — созданы CSV и диаграммы.
- [ ] Выполнен `python case-metrics/render_report.py` — создан файл `LangChain_Bot_Performance_Report.md`.
- [ ] Рядом с отчётом лежат исходные логи и агрегаты (для проверяемости и пересчёта p95).

---

## Траблшутинг

- Пустые RAW‑файлы: убедитесь в `LOG_FORMAT=structured` и используйте флаг `--no-log-prefix` при сборе логов.
- Нет `tools_used`: проверьте, что в логах есть `token_usage` или `run_complete`. Для экспериментов «без инструментов» задавайте вопросы, не требующие MCP.
- Нет диаграмм: если данных мало/нет — соответствующие PNG не создаются. Это норма.
- Некорректное время/даты: поле `ts` должно быть валидным ISO‑8601 UTC.
- `tool_summary.csv` не появился: включите эмиссию `operation=tool_call` на MCP.

