### Промпты и контекст

Шаблон промпта (`app/prompts.py`):

- `ChatPromptTemplate`: System → History → Human (`prompt_template`)
- `SYSTEM_PROMPT` - из настроек (env/runtime)

Дополнительные контексты (подхватываются в узле `agent`, `app/graph.py`):

- `GLOBAL_PROMPT_DEFAULT` ← `app/global_prompt.txt`
- `BASIC_PROMPT_DEFAULT` ← `app/basic_prompt.txt`
- `PRODUCT_PROMPT_DEFAULT` ← `app/product_prompt.txt`
- `STAGE_MAP_PROMPT_DEFAULT` ← `app/stage_map.txt`
- `ANALYTICS_PROMPT_DEFAULT` ← `app/analytics_prompt.txt` (используется узлом `analysis`)

Управление в рантайме:

- `PATCH /api/prompts/{name}` - обновляет файл и синхронно обновляет переменные в `prompts.py` и `graph.py`
- `PATCH /api/config` с `system_prompt` - перестраивает `ChatPromptTemplate`

Список допустимых `{name}`:

- `global_prompt`, `basic_prompt`, `product_prompt`, `stage_map`, `analytics_prompt`


