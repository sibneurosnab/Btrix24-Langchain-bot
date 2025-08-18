# 05. Безопасность и авторизация

## Авторизация (cookie‑based)

- Логин: `/login` вызывает `/api/auth/exchange` (проксируется в бэкенд). В ответ приходит `Set‑Cookie: access_token`.
- Все дальнейшие запросы идут с `credentials: include`.
- При `401 Unauthorized` фронт редиректит на `/login` (см. `lib/auth.ts`).

## Роли и доступ

- `/aprokat-bot/settings` вызывает `/api/auth/me` и проверяет `scopes` (нужны `director` или `admin`).
- Промпты и системные параметры (модель, память) доступны только соответствующим ролям.

## Прокси и cookie

- `app/api/[...path]/route.ts` корректирует `Set‑Cookie` (domain/secure/samesite) и передаёт тело стрима как есть.
- Для `SameSite=None` принудительно устанавливается `Secure`.

## Безопасный рендер ответов

- DOMPurify для очистки HTML
- Игнорирование служебных блоков (например, `token_usage`)

## Корреляция запросов

- UI проставляет заголовок `X-Correlation-ID` (uuid) на чатовые вызовы.


