# 02. Архитектура

## Общая схема

```text
┌──────────────────────────┐        ┌───────────────────────────────┐
│        UI_aprokat        │  HTTP  │          langchain_bot        │
│  Next.js App Router      │◀──────▶│  FastAPI + SSE + Redis        │
└─────────────▲────────────┘        └─────────────▲─────────────────┘
              │                                     │
              │ fetch /api/* (proxy)                │ SSE /api/chat
              │                                     │ Set-Cookie (JWT)
       app/api/[...path]/route.ts                   │
              │                                     │
       Браузер (cookie, UI)                         │
```

- Все вызовы к бекенду идут через прокси `app/api/[...path]/route.ts`, который:
  - перенаправляет `/api/*` на `LANGCHAIN_BOT_URL`
  - корректно переносит `Set-Cookie` (в том числе с доменом/портом)
  - сохраняет стрим‑тела и SSE

## Директории и ключевые файлы

- `app/(main)/aprokat-bot/` - чат по умолчанию (без истории)
- `app/(main)/aprokat-bot/[chatId]/` - чат с историей сессии
- `app/(main)/aprokat-bot/settings/` - настройки для ролей `director`/`admin`
- `app/api/[...path]/route.ts` - прокси `/api/*` в `langchain_bot`
- `app/login/` - страница входа (получение JWT в http‑only cookie через прокси)
- `components/chat/*` - рендер и ввод чата
- `components/sidebar.tsx` - список чатов, настройки, логин/логаут
- `lib/auth.ts` - `fetchWithAuth` (credentials=include) и заголовки `X-Correlation-ID`
- `Dockerfile` - сборка UI как standalone образа

## Потоки данных (чат `[chatId]`)

1) Пользователь пишет сообщение → `fetchWithAuth('/api/chat')`
2) Прокси пересылает запрос в `langchain_bot`, включая `X-Correlation-ID`
3) Ответ идёт SSE‑потоком → UI парсит токены `eventsource-parser` и пишет в DOM через `streaming-markdown`
4) По маркеру `[DONE]` поток завершается, HTML фиксируется в состоянии

## Роли и доступ

- Авторизованный пользователь (cookie `access_token`) - доступ к чату и списку сессий
- `director`/`admin` - доступ к `/aprokat-bot/settings` и `/api/config`, `/api/prompts/*`


