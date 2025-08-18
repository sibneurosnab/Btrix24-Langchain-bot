### Аутентификация и роли

JWT (`HS256`) генерируется сервисом (`app/auth.py` / `generate_keys.py`) и хранится клиенту как http‑only cookie `access_token`. Также можно передавать в заголовке `Authorization: Bearer <JWT>`.

Набор ролей (`app/models/common.py`):

- `employee` - базовый доступ к чату/истории/сессиям
- `director` - доступ к управлению промптами и аналитическому промпту
- `admin` - доступ к конфигурации и управлению пользователями

Зависимости доступа (`app/auth.py`):

- `ChatAccess = EmployeeAccess()` - employee/director/admin
- `DirectorAccess()` - director/admin
- `AdminAccess()` - admin

Хранилище пользователей в Redis:

- `user:<username>:password` - bcrypt‑хеш пароля
- `user:<username>:scopes` - CSV ролей, например `employee,director`

CLI управление (локально):

```bash
cd langchain_bot
python generate_keys.py create john secret --scopes employee director
python generate_keys.py create-admin alice topsecret
python generate_keys.py list
python generate_keys.py token alice --scopes admin
python generate_keys.py delete john
```
