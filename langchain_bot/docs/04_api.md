### REST API

База: `/api/*`

#### Чат и история (employee+)

- POST `/api/chat`
  - Body: `{ session_id, message }`
  - Resp: `text/event-stream` (чанки текста + финальный `token_usage`)
- GET `/api/history`
  - Query: `session_id`
  - Resp: `{ messages: [{role, message, created_at}, ...] }`
- DELETE `/api/history`
  - Query: `session_id`
  - Resp: `{ status: "deleted" }`

- #### Сессии (employee+)

- GET `/api/sessions`
  - Resp: `{ sessions: [{ session_id, last_active, name? }, ...] }`
- PATCH `/api/sessions/{session_id}`
  - Body: `{ name }`
  - Resp: `{ session_id, name }`

#### Промпты (director+)

- GET `/api/analytics-prompt`, PATCH `/api/analytics-prompt`
  - Body (PATCH): `{ content }`
  - Файл: `app/analytics_prompt.txt` (синхронизируется в рантайм)
- GET `/api/prompts/{name}`, PATCH `/api/prompts/{name}`
  - name ∈ {`global_prompt`, `basic_prompt`, `product_prompt`, `stage_map`, `analytics_prompt`}
  - Body (PATCH): `{ content }`

- #### Конфигурация (admin)

- GET `/api/config`
  - Resp: `{ memory_keep_pairs, openai_model, mcp_server_url, system_prompt }`
- PATCH `/api/config`
  - Partial body: `{ memory_keep_pairs?, openai_model?, mcp_server_url?, system_prompt? }`

- #### Аутентификация и пользователи

- POST `/api/auth/exchange` (public)
  - Body: `{ username, password }`
  - Resp: `{ access_token, token_type, username }` + http‑only cookie `access_token`
- GET `/api/auth/me` (employee+)
  - Resp: `{ username, scopes }`
- POST `/api/auth/logout` (public)
  - Resp: `{ message }`
- POST `/api/users` (admin)
  - Body: `{ username, password, scopes }`
- DELETE `/api/users/{username}` (admin)

- #### Здоровье

- GET `/api/health` (public): `{ status: "ok", service: "langchain-bot" }`

Пример запроса к чату:

```bash
curl -N -X POST http://localhost:8000/api/chat \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"session_id":"demo","message":"Покажи детали сделки 5336"}'
```


