## Каталог инструментов Bitrix24 (MCP)

Группы инструментов:

- Сделки: `get_deal_list`, `get_deal_details`, `get_deal_product_rows`, `get_deal_activities`, `get_deal_timeline_comments`.
- Лиды: `get_lead_list`, `get_lead_details`, `get_lead_activities`, `get_lead_timeline_comments`.
- Аналитика: `deep_deal_analysis`, `deep_lead_analysis` (all‑in‑one отчёты с метриками).
- Звонки: `analyze_deal_call`, `analyze_lead_call` (транскрибация — при наличии OAuth и Whisper).
- Отчётность: `get_sales_funnel_deals`, `get_stage_duration_stats`, `get_deals_value_aggregate`, `get_leads_count_aggregate`, `get_manager_report`.
- Диалоги: `format_whatsapp_dialogue`.

Все инструменты описаны типами Pydantic и валидируют входные параметры. Возвращают JSON, удобный для чтения LLM.

