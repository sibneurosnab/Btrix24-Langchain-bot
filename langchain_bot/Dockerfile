FROM python:3.12-slim

# ── 1. Устанавливаем корневые сертификаты ──────────────────────────────
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates \
 && rm -rf /var/lib/apt/lists/*

# ── 2. Работаем в /app ─────────────────────────────────────────────────
WORKDIR /app

# ── 3. Устанавливаем Python-зависимости (отдельным слоем для кэша) ────
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ── 4. Копируем код приложения ────────────────────────────────────────
COPY app/ app/

# ── 5. Создаём директорию для логов ────────────────────────────────────
RUN mkdir -p log

ENV PYTHONUNBUFFERED=1
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
