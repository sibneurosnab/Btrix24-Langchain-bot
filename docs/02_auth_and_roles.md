## Аутентификация и роли

- Пользователи и роли (`admin`, `director`, `employee`) хранятся в Redis:
  - `user:<username>:password` — bcrypt‑хеш
  - `user:<username>:scopes` — CSV‑строка ролей
- Обмен логина/пароля на JWT: `POST /api/auth/exchange`.
  - Выдаётся JWT (HS256, 24 часа) и ставится http‑only cookie `access_token`.
  - Флаг `Secure` управляется `AUTH_COOKIE_SECURE` (по умолчанию True).
- Проверка токена — через зависимость `verify_jwt_token`.
- Ограничение доступа:
  - Chat: `EmployeeAccess` (employee/director/admin)
  - Director: просмотр/изменение промптов
  - Admin: изменение конфигурации и управление пользователями

CLI‑утилита `generate_keys.py` для управления пользователями (см. `langchain_bot/AUTH_SETUP.md`).

