### Траблшутинг

- Не работает вход: `Invalid username or password`
  - Проверьте, что пользователь создан в Redis; используйте `generate_keys.py list`

- 401/403 при обращении к API
  - Передайте JWT в `Authorization: Bearer ...` или выполните `/auth/exchange` для установки cookie
  - Проверьте роли: `employee`/`director`/`admin`

- Redis ошибки подключения
  - Проверьте `REDIS_URL`, запущен ли Redis

- MCP‑сервер недоступен
  - Проверьте `MCP_SERVER_URL`, контейнер `mcp-bitrix-true-langgraph`, сеть docker

- CORS ошибки в браузере
  - Добавьте фронтенд‑домен в `CORS_ORIGINS_JSON`

- Долгий первый запрос (TTFT)
  - На старте прогревается tiktoken; сервис делает предварительную загрузку, но при смене модели возможна задержка - дождитесь тёплого кэша

- Не применяются изменения модели/промптов
  - Используйте `PATCH /api/config` или `PATCH /api/prompts/{name}`; проверьте, что ответ `status: updated`


