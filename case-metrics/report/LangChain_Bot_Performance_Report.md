# LangChain Bot — отчёт по метрикам производительности

---
**Версия отчёта:** v0.2  
**Диапазон тестов:** 2025-08-15 – 2025-08-15  
**Кол-во прогонов:** 31  
**Модель:** gpt-4o-mini  
**Потоковая выдача:** смешанный  
**Окружение (среда/инфраструктура):** staging  
**Нагрузка:** manual 30 runs  
**Датасет запросов:** ad-hoc (анонимизировано=true)

---

## TL;DR (резюме)
- **TTFT p95:** 6,7 с • **TTLT p95:** 11,9 с • **Agent step p95:** 7,3 с  
- **Steps/run p50:** 2 • **Steps/run p95:** 3
- **С инструментами:** TTFT p95 8,7 с, TTLT p95 12,6 с  
- **Без инструментов:** TTFT p95 2,2 с, TTLT p95 6,5 с  


---

## Определения метрик
- **TTFT (Time To First Token):** `t_first_token_sent - t_request_received`.
- **TTLT (Time To Last Token, end-to-end):** `t_last_token_sent - t_request_received`. Это не time-to-live.
- **Agent step time:** длительность одной итерации агента (LLM-вызов); агрегируем **p95** по всем шагам.
- **Steps per run:** число итераций агента на один пользовательский запрос.
- **Сегментация:** `tools_used` принимает значения `true`/`false` (был ли хотя бы один вызов инструмента/Bitrix24).

---

## Основные метрики

### Итог по всем прогонам
| Метрика            | p50     | p95     | p99     | p99.9   | max     | Примечание |
|--------------------|---------|---------|---------|---------|---------|------------|
| **TTFT**           | 3 297 | 6 714 | 11 038 | 12 498 | 12 661 | мс |
| **TTLT**           | 6 053  | 11 879  | 13 589  | 14 236  | 14 308  | мс |
| **Agent step**     | 1 530 | 7 280 | 8 256 | –       | 8 377 | мс |
| **Steps/run**      | 2| 3| –       | –       | 3| шагов |

### Сегментация: с инструментами vs без
| Сегмент            | N   | TTFT p50 | TTFT p95 | TTLT p50 | TTLT p95 | Agent step p95 | Steps/run p50 | Steps/run p95 |
|--------------------|----:|---------:|---------:|--------:|--------:|---------------:|--------------:|--------------:|
| **С инструментами**| 15     | 4 485 | 8 743 | 9 535 | 12 631 | 7 657 | 3 | 3 |
| **Без инструментов**| 16 | 1 294 | 2 221 | 2 532 | 6 510 | 6 470 | 1 | 1 |

---

## Качество и устойчивость
| Показатель                           | Значение |
|-------------------------------------|---------:|
| Ошибки инструментов (recoverable)   | 0 |
| Таймауты LLM                        | 0 |
| Таймауты инструментов               | 0 |
| Повторные попытки (retry)           | 0 |



---

## Визуализация

**Распределение TTLT (мс)**  
<img src="charts/ttlt_dist.png" alt="Распределение TTLT" width="600" height="400">

**TTFT: сравнение сегментов**  
<img src="charts/ttft_by_segment.png" alt="TTFT: с/без инструментов" width="600" height="400">

**Распределение «шагов на прогон»**  
<img src="charts/steps_hist.png" alt="Шаги на прогон" width="600" height="400">

**Доля прогонов с инструментами**  
<img src="charts/tools_share.png" alt="Доля с инструментами" width="600" height="400">

**TTFT ECDF**  
<img src="charts/ttft_ecdf.png" alt="ECDF TTFT" width="600" height="400">

**TTLT ECDF**  
<img src="charts/ttlt_ecdf.png" alt="ECDF TTLT" width="600" height="400">

---

## Методология
- **Сбор данных:** структурированные JSONL-логи (`operation ∈ {TTFT, TTLT, agent_step, steps_count, run_complete}`, поля: `ts, request_id, session_id, duration_ms, tools_used, step_index, steps`).
- **TTFT:** первый непустой chunk в SSE-стриме.
- **TTLT:** момент завершения стрима/последнего chunk.
- **Agent step:** длительность одной LLM-итерации: от `on_chat_model_start` до `on_chat_model_end`.
- **Сегментация:** `tools_used = true`, если был хотя бы один вызов инструмента (события `on_tool_*` или наличие `ToolMessage` в финальных сообщениях).
- **Исключения из выборки:** .
- **Статистика:** p50/p95 рассчитаны на 31 прогонах; шаговый p95 — по совокупности всех шагов.

---

## Воспроизводимость

- **Конфиги:** `reproducibility/config_snapshot.yaml`
- **Датасет запросов:** `data/derived/dataset_prompts.jsonl` (PII удалены)
- **Сырые логи:** `data/raw/2025-08-15_run_*.jsonl`
- **Агрегаты:** `data/derived/runs_agg.csv`, `data/derived/steps_all.csv`

---

## Приложение A — схема логов (JSONL, пример строк)
```json
// пример
{ "ts": "", "request_id": "r-001", "session_id": "s-001", "operation": "TTFT", "duration_ms": 482, "tools_used": false }
{ "ts": "", "request_id": "r-001", "session_id": "s-001", "operation": "agent_step", "step_index": 1, "duration_ms": 1540 }
{ "ts": "", "request_id": "r-001", "session_id": "s-001", "operation": "TTLT", "duration_ms": 2100, "steps": 1, "tools_used": false }
```

## Приложение B — агрегированная строка по запуску (CSV)
```csv
// пример
date,request_id,tools_used,ttft_ms,ttl_ms,steps,agent_step_p95_ms
2025-08-15T06:58:08.559908Z,r-001,false,482,2100,1,1540
```

