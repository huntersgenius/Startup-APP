# syntax=docker/dockerfile:1

# --- build stage: resolve dependencies into a wheel cache ------------------
FROM python:3.11-slim AS builder

WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
 && pip wheel --no-cache-dir --wheel-dir /wheels -r requirements.txt

# --- runtime --------------------------------------------------------------
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# curl is only here for the healthcheck below.
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl \
 && rm -rf /var/lib/apt/lists/*

# Never run the API as root.
RUN useradd --create-home --uid 10001 tayyor
WORKDIR /app

COPY --from=builder /wheels /wheels
COPY requirements.txt .
RUN pip install --no-cache-dir --no-index --find-links=/wheels -r requirements.txt \
 && rm -rf /wheels

COPY --chown=tayyor:tayyor alembic.ini ./
COPY --chown=tayyor:tayyor migrations ./migrations
COPY --chown=tayyor:tayyor app ./app

USER tayyor
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/health || exit 1

# Run migrations before serving. `upgrade head` is a no-op when the database
# is already current, so this is safe on every restart.
#
# The app refuses to start if TAYYOR_JWT_SECRET / TAYYOR_ADMIN_TOKEN are still
# the shipped defaults while TAYYOR_ENVIRONMENT is anything other than
# local/test/dev/development — see app/config.py.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]
