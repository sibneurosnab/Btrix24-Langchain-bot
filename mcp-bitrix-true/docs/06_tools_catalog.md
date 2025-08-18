# 06. Каталог инструментов (MCP Tools)

Инструменты определены в `app/mcp_tools/*.py` и регистрируются через декоратор `@app.tool(...)`. Ниже - точные параметры по коду (обязательные/опциональные) и формат ответа.

## Сделки (`deal_tools.py`)

- `get_deal_list`
  - Обязательные: -
  - Опциональные: `select_fields`, `filter_params`, `order`, `start`, `fetch_all`, `date_create_from`, `date_create_to`, `date_from`, `date_to`, `close_date_from`, `close_date_to`, `begin_date_from`, `begin_date_to`
  - Возвращает: `{ "deals": list }`
  - Что это: Список сделок по фильтрам (дата создания/закрытия/начала, ответственный, стадия и др.) с поддержкой постраничности и выбора полей.
  - Использует Bitrix: `crm.deal.list`

- `get_deal_details(deal_id)`
  - Обязательные: `deal_id`
  - Опциональные: `select_fields`
  - Возвращает: `{ "deal_details": dict }`
  - Что это: Детальная карточка сделки с указанным набором полей.
  - Использует Bitrix: `crm.deal.get`

- `get_deal_product_rows(deal_id)`
  - Обязательные: `deal_id`
  - Возвращает: `{ "product_rows": list }`
  - Что это: Товарные позиции сделки (строки товаров).
  - Использует Bitrix: `crm.deal.productrows.get`

- `get_deal_activities(deal_id)`
  - Обязательные: `deal_id`
  - Опциональные: `select_fields`, `fetch_all`
  - Возвращает: `{ "activities": list }`
  - Что это: Активности, связанные со сделкой (звонки, задачи, письма и др.).
  - Использует Bitrix: `crm.activity.list`

- `get_deal_timeline_comments(deal_id)`
  - Обязательные: `deal_id`
  - Опциональные: `select_fields`, `fetch_all`
  - Возвращает: `{ "comments": list[str] }`
  - Что это: Комментарии таймлайна сделки (в т.ч. сообщения интеграций WhatsApp/Telegram/Wazzup), очищенные от служебной разметки.
  - Использует Bitrix: `crm.timeline.comment.list`

## Лиды (`lead_tools.py`)

- `get_lead_list`
  - Обязательные: -
  - Опциональные: `select_fields`, `filter_params`, `order`, `start`, `fetch_all`, `date_create_from`, `date_create_to`, `date_from`, `date_to`, `date_modify_from`, `date_modify_to`
  - Возвращает: `{ "leads": list }`
  - Что это: Список лидов по фильтрам (дата создания/модификации, ответственный и др.) с поддержкой постраничности и выбора полей.
  - Использует Bitrix: `crm.lead.list`

- `get_lead_details(lead_id)`
  - Обязательные: `lead_id`
  - Опциональные: `select_fields`
  - Возвращает: `{ "lead_details": dict }`
  - Что это: Детальная карточка лида с указанным набором полей.
  - Использует Bitrix: `crm.lead.get`

- `get_lead_activities(lead_id)`
  - Обязательные: `lead_id`
  - Опциональные: `select_fields`, `fetch_all`
  - Возвращает: `{ "activities": list }`
  - Что это: Активности, связанные с лидом (звонки, задачи и др.).
  - Использует Bitrix: `crm.activity.list`

- `get_lead_timeline_comments(lead_id)`
  - Обязательные: `lead_id`
  - Опциональные: `select_fields`, `fetch_all`
  - Возвращает: `{ "comments": list[str] }`
  - Что это: Комментарии таймлайна лида (в т.ч. WhatsApp/Telegram сообщения и заметки), очищенные от лишней разметки.
  - Использует Bitrix: `crm.timeline.comment.list`

## Звонки (`call_tools.py`)

- `analyze_deal_call(deal_id, with_transcript=true)`
  - Обязательные: `deal_id`
  - Опциональные: `with_transcript` (по умолчанию `true`)
  - Возвращает: `{ "calls": list[{ activity_id, start_time, end_time, duration, responsible, transcript? }] }`
  - Что это: Звонки по сделке и (если есть) связанному лиду; при OAuth скачивает запись и выполняет транскрипцию (Whisper), в webhook режиме транскрипция недоступна.
  - Использует Bitrix: `crm.deal.get`, `crm.lead.list`, `crm.activity.list`, `crm.activity.get`, `disk.file.get`, `disk.file.getPublicLink`

- `analyze_lead_call(lead_id, with_transcript=true)`
  - Обязательные: `lead_id`
  - Опциональные: `with_transcript` (по умолчанию `true`)
  - Возвращает: `{ "calls": list[...] }`
  - Что это: Звонки по лиду; при OAuth — попытка транскрипции записей, при webhook — без транскрипции.
  - Использует Bitrix: `crm.activity.list`, `crm.activity.get`, `disk.file.get`, `disk.file.getPublicLink`

Примечание: в режиме webhook поле `transcript` содержит строку «Звонки недоступны при Webhook, только Oauth».

## Диалоги (`dialogue_tools.py`)

- `format_whatsapp_dialogue(entity_id, entity_type)`
  - Обязательные: `entity_id`
  - Опциональные: `entity_type` (`deal` | `lead`, по умолчанию `deal`)
  - Возвращает: `{ deal_dialogue, deal_notes }` или `{ lead_dialogue, lead_notes }`
  - Что это: Преобразует комментарии таймлайна в диалог WhatsApp/Telegram и отдельные заметки; удаляет служебные элементы (картинки/теги Wazzup и пр.).
  - Использует Bitrix: `crm.timeline.comment.list`

## Глубокая аналитика (`analysis_tools.py`)

- `deep_deal_analysis(deal_id, with_transcript=true)`
  - Обязательные: `deal_id`
  - Опциональные: `with_transcript` (по умолчанию `true`)
  - Возвращает: `{ deal: {...}, lead_of_this_deal: {...} }`
  - Что это: Комплексный анализ сделки: детали, история стадий, задачи (`CRM_TODO`), звонки (опц. транскрипция), диалог WhatsApp/Telegram, сводные метрики (кол-во звонков/задач, длительность стадий, статус).
  - Использует Bitrix: `crm.stagehistory.list`, `crm.activity.list` (задачи), а также инструменты `get_deal_details`, `analyze_deal_call`, `format_whatsapp_dialogue`.

- `deep_lead_analysis(lead_id, with_transcript=true)`
  - Обязательные: `lead_id`
  - Опциональные: `with_transcript` (по умолчанию `true`)
  - Возвращает: объект с полями, аналогичными блоку `lead_of_this_deal`
  - Что это: Комплексный анализ лида: детали, история стадий, задачи, звонки (опц. транскрипция), диалог, метрики.
  - Использует Bitrix: `crm.stagehistory.list`, `crm.activity.list`, а также инструменты `get_lead_details`, `analyze_lead_call`, `format_whatsapp_dialogue`.

## Агрегаты и отчётность

- `get_deals_value_aggregate`
  - Обязательные: -
  - Опциональные: `date_from`, `date_to`, `responsible_id`
  - Результат: сумма поля `OPPORTUNITY` (бюджет сделок по выборке) и количество сделок
  - Что это: Агрегированная выручка и число сделок за период/по ответственному.
  - Использует Bitrix: `crm.deal.list`

- `get_leads_count_aggregate`
  - Обязательные: -
  - Опциональные: `date_from`, `date_to`, `responsible_id`
  - Результат: количество лидов
  - Что это: Количество лидов за период/по ответственному.
  - Использует Bitrix: `crm.lead.list`

- `get_sales_funnel_deals`
  - Обязательные: -
  - Опциональные: `pipeline_id`, `date_from`, `date_to`, `responsible_id`
  - Результат: распределение количества сделок по стадиям (`STAGE_ID`)
  - Что это: Воронка сделок — подсчёт количества по стадиям за период/воронку/ответственного.
  - Использует Bitrix: `crm.deal.list` (агрегация по `STAGE_ID` выполняется на стороне клиента)

- `get_stage_duration_stats`
  - Обязательные: -
  - Опциональные: `date_from`, `date_to`, `pipeline_id`, `responsible_id`, `max_deals` (по умолчанию 200)
  - Результат: средняя длительность по стадиям (секунды)
  - Что это: Среднее время нахождения в стадиях по множеству сделок на основе истории стадий.
  - Использует Bitrix: `crm.deal.list`, `crm.stagehistory.list`

- `get_manager_report`
  - Обязательные: `manager_id`
  - Опциональные: `date_from`, `date_to`
  - Результат: сводка по менеджеру (число лидов/сделок, сумма по `OPPORTUNITY`, средний чек)
  - Что это: Ключевые метрики менеджера за период.
  - Использует Bitrix: `crm.lead.list`, `crm.deal.list`

## Комплексные отчёты (`comprehensive_tools.py`)

- `get_deal_full_report(deal_id)`
  - Обязательные: `deal_id`
  - Результат: детали + товары + активности + комментарии
  - Что это: Комплексный отчёт, объединяющий результаты инструментов по сделке в один ответ (detalization + product rows + activities + timeline comments).
