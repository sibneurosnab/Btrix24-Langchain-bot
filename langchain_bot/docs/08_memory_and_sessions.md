### Память, история и сессии (Redis)

Ключи истории (`app/memory.py`):

- `session:{user_id}:{session_id}:msgs` - список JSON записей `{role, message, created_at}`
  - FIFO ограничение: `MEMORY_KEEP_PAIRS * 2` элементов
  - TTL: 7 дней

Запись истории:

- Вызывается из `run_graph` после завершения шага, сохраняет `user_last` и `assistant_last`
- Параллельно регистрирует сессию в ZSET

Список сессий:

- ZSET `sessions:{user_id}` → `{session_id: last_active_ts}`
- Резервный путь при отсутствии ZSET: сканирование ключей `session:{user_id}:*:msgs`
- Названия чатов: `session_names:{user_id}` (Hash: `{session_id: name}`)

API:

- `GET /api/sessions` - `{ sessions: [{session_id, last_active, name?}, ...] }`
- `PATCH /api/sessions/{session_id}` - обновление имени; также регистрирует активность
- `GET /api/history` / `DELETE /api/history` - чтение/очистка истории по сессии


