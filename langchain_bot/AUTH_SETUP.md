# 🔐 Настройка аутентификации LangChain Bot

## 📝 Новая система аутентификации

Система теперь использует:
- **JWT токены** для всех API запросов
- **База пользователей в Redis** с хешированными паролями
- **Три уровня доступа**: admin, director, employee

## 🚀 Быстрый старт

### 1. Откройте консоль в корне проекта и создайте первого администратора

> ВАЖНО: все команды ниже **выполняются внутри контейнера** `langchain-bot`,
> чтобы пользователь попадал именно в тот Redis, который использует сервис.

#### Linux / macOS (bash/zsh)

```bash
# Создать администратора
docker compose run --rm langchain-bot \
    python generate_keys.py create-admin admin admin

# Создать директора
docker compose run --rm langchain-bot \
    python generate_keys.py create director123 password123 --scopes director

# Создать сотрудника
docker compose run --rm langchain-bot \
    python generate_keys.py create employee1 pass123 --scopes employee
```

#### Windows (PowerShell)

```powershell
# В PowerShell обратный слеш `\` в конце строки не нужен.
# Если пароль содержит спец-символы (&, $, ^ и т.д.) — заключите его в кавычки.

# Создать администратора
docker compose run --rm langchain-bot python generate_keys.py create-admin admin "admin"

# Создать директора
docker compose run --rm langchain-bot python generate_keys.py create director123 "password123" --scopes director

# Создать сотрудника
docker compose run --rm langchain-bot python generate_keys.py create employee1 "pass123" --scopes employee
```

### 2. Посмотреть список пользователей

```bash
docker compose exec langchain-bot python generate_keys.py list
```

### 3. Управление пользователями

```bash
# Удалить пользователя
docker compose exec langchain-bot python generate_keys.py delete <username>

# Сгенерировать JWT токен (для отладки/Postman)
docker compose exec langchain-bot python generate_keys.py token <username> --scopes admin
```

> ⚠️  Если по какой-то причине вы запускаете `generate_keys.py` **с хоста**,
> установите переменную окружения `REDIS_URL`, указывающую ровно на тот же
> экземпляр Redis, что и контейнер (обычно `redis://localhost:6379/0`).
> Иначе пользователь будет создан «в пустом» Redis, и при логине вы получите
> `Invalid username or password`.

## 🔑 Уровни доступа

| Роль | Права доступа |
|------|---------------|
| **admin** | • Полный доступ ко всем функциям<br>• Управление пользователями<br>• Изменение конфигурации |
| **director** | • Доступ к чату<br>• Просмотр и изменение аналитических промптов<br>• История сообщений |
| **employee** | • Только доступ к чату<br>• История сообщений |

## 🌐 Процесс аутентификации

1. **Вход в систему**:
   - Пользователь заходит на `/login`
   - Вводит username и password
   - Получает JWT токен в http-only cookie

2. **Использование токена**:
   - Токен сохраняется в **http-only cookie** с флагами `Secure`, `SameSite=Lax`
   - Автоматически отправляется браузером со всеми запросами (credentials: 'include')
   - Срок действия: 24 часа
   - **Защита от XSS**: токен недоступен из JavaScript

3. **Выход из системы**:
   - Http-only cookie удаляется сервером
   - Редирект на `/login`

## ⚙️ Конфигурация

### Обязательные переменные окружения (.env)

```bash
# JWT секретный ключ (минимум 64 символа)
JWT_SECRET_KEY=ваш-супер-секретный-ключ-минимум-64-символа-для-безопасности

# Redis URL
REDIS_URL=redis://redis:6379/0

# CORS (домены, которым разрешены запросы)
CORS_ORIGINS_JSON=["http://ui-aprokat:3000","https://aprokat.purecustoms.ru"]
```

### API эндпоинты

| Метод | Путь | Доступ | Описание |
|-------|------|--------|----------|
| POST | `/api/auth/exchange` | Публичный | Обмен username/password на JWT |
| GET | `/api/auth/me` | Авторизован | Информация о текущем пользователе |
| POST | `/api/chat` | Employee+ | Отправка сообщения в чат |
| GET | `/api/history` | Employee+ | История сообщений |
| DELETE | `/api/history` | Employee+ | Удаление истории |
| GET | `/api/config` | Admin | Получение конфигурации |
| PATCH | `/api/config` | Admin | Изменение конфигурации |
| GET | `/api/analytics-prompt` | Director+ | Получение промпта |
| PATCH | `/api/analytics-prompt` | Director+ | Изменение промпта |
| POST | `/api/users` | Admin | Создание пользователя |
| DELETE | `/api/users/{username}` | Admin | Удаление пользователя |

## 🛡️ Безопасность

1. **Пароли**: Хешируются с помощью bcrypt
2. **JWT токены**: Подписываются секретным ключом
3. **Http-only cookie**: Токены хранятся в http-only cookie, защищая от XSS-атак
4. **Secure флаг**: Cookie передаются только по HTTPS
5. **SameSite=Lax**: Защита от CSRF-атак
6. **CORS**: Ограничивает доступ только разрешенным доменам
7. **Срок действия токенов**: 24 часа
8. **Rate limiting**: Защита от брутфорса на эндпоинте входа

## 🐳 Docker Compose

Убедитесь, что в `docker-compose.yml`:

```yaml
langchain-bot:
  environment:
    JWT_SECRET_KEY: ${JWT_SECRET_KEY}
    REDIS_URL: ${REDIS_URL}
    CORS_ORIGINS_JSON: ${CORS_ORIGINS_JSON}

ui-aprokat:
  environment:
    JWT_SECRET_KEY: ${JWT_SECRET_KEY}
    LANGCHAIN_BOT_URL: http://langchain-bot:8000
```

## 🔧 Устранение неполадок

### "Invalid username or password"
- Проверьте, что пользователь создан: `python generate_keys.py list`
- Убедитесь, что пароль правильный

### "Bearer token required"
- Проверьте, что браузер принимает cookie (попробуйте открыть инструменты разработчика → Application → Cookies)
- Проверьте срок действия токена
- Убедитесь, что запросы отправляются с `credentials: 'include'`

### CORS ошибки
- Убедитесь, что домен добавлен в `CORS_ORIGINS_JSON`
- Проверьте, что используется правильный протокол (http/https)

### Redis connection error
- Проверьте, что Redis запущен: `docker ps | grep redis`
- Проверьте URL подключения в `.env`
