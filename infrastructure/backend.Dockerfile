ARG FULL_MODELS=0
FROM python:3.12.16-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14 AS runtime
COPY --from=ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f /uv /usr/local/bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:${PATH}"
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home truthlens
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-default-groups --link-mode copy

FROM runtime AS runtime-0
ENV TRUTHLENS_FULL_MODELS=0

FROM runtime AS runtime-1
ENV TRUTHLENS_FULL_MODELS=1
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-default-groups --group full --link-mode copy

FROM runtime-${FULL_MODELS} AS backend
COPY backend backend
COPY ml ml
COPY infrastructure/migrations infrastructure/migrations
COPY alembic.ini .
USER 10001
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]
