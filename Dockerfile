# syntax=docker/dockerfile:1

# ---- Frontend build ----
FROM node:26-bookworm-slim AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/index.html frontend/tsconfig.json frontend/vite.config.ts ./
COPY frontend/src ./src
RUN npm run build

# ---- Runtime ----
FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    KAPSA_DB_PATH=/data/kapsa.db \
    KAPSA_ENV_PATH=/data/.env

WORKDIR /app

RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin kapsa \
    && mkdir -p /data \
    && chown kapsa:kapsa /data

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend/app ./backend/app
COPY backend/data/freedict ./backend/data/freedict
COPY backend/data/seed_texts.json ./backend/data/seed_texts.json
COPY scripts/fetch_model.py ./scripts/fetch_model.py
COPY --from=frontend /build/frontend/dist ./frontend/dist

RUN chown -R kapsa:kapsa /app

USER kapsa

# The model is not in Git: download and verify it during the image build.
RUN python scripts/fetch_model.py

VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).read()"

CMD ["python", "-m", "uvicorn", "app.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000"]
