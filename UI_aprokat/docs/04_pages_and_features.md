# 04. Страницы и функциональные блоки

## Навигация и layout

- `app/layout.tsx` - корневой layout, провайдеры темы и авторизации, Toaster
- `app/(main)/layout.tsx` - основной макет: левый `Sidebar` + контент
- `components/sidebar.tsx` - список чатов, кнопки «новый чат», «настройки», логаут, имя пользователя

## Чатовые страницы

- `app/(main)/aprokat-bot/page.tsx` - быстрый старт чата без сохранения истории (генерирует `session_id` на лету)
- `app/(main)/aprokat-bot/[chatId]/page.tsx` - чат с историей (подгружает через `/api/history`)

Фичи:

- SSE‑стриминг с рендером Markdown в HTML (streaming‑markdown → DOM)
- Безопасная очистка HTML через DOMPurify
- Скрытие служебных блоков `token_usage` из рендера
- Копирование ответа, индикатор «Читать далее» для длинных сообщений пользователя
- Прикрепление файлов (UI‑заглушка в текущей версии)

## Настройки

- `app/(main)/aprokat-bot/settings/page.tsx` - доступно для `director`/`admin`
  - Глобальный промпт (`/api/prompts/global_prompt`)
  - Системный промпт (`/api/config` → `system_prompt`)
  - Выбор модели (`/api/config` → `openai_model`)
  - Память контекста (`/api/config` → `memory_keep_pairs`)

Контроль доступа реализован через `/api/auth/me` и проверку ролей.

## Авторизация

- `app/login/page.tsx` - форма логина: отправка логина/пароля в `/api/auth/exchange`, установка http‑only cookie
- `lib/auth.ts` - `fetchWithAuth` всегда включает cookie и на `401` редиректит на `/login`


