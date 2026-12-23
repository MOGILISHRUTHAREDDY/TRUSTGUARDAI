FROM node:22.24.0-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400 AS frontend
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ .
RUN npm run build

FROM python:3.12.16-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14
COPY --from=ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f /uv /usr/local/bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_PYTHON_DOWNLOADS=never \
    TRUTHLENS_FRONTEND_DIST=/app/dist TRUTHLENS_ARTIFACTS=/app/artifacts \
    PATH="/app/.venv/bin:${PATH}"
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home truthlens
ARG FULL_MODELS=0
ENV TRUTHLENS_FULL_MODELS=${FULL_MODELS}
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv \
    if [ "$FULL_MODELS" = "1" ]; then \
      uv sync --locked --no-default-groups --group full --link-mode copy; \
    else uv sync --locked --no-default-groups --link-mode copy; fi
COPY backend backend
COPY ml ml
COPY --from=frontend /build/dist /app/dist
# The named context stays private. Only the locked, verified files are copied into the image.
COPY artifacts.lock.json ./
COPY scripts/restore_models.py scripts/
RUN --mount=type=bind,from=model_artifacts,target=/reviewed-artifacts \
    python scripts/restore_models.py /reviewed-artifacts --restore-to /app/artifacts
USER 10001
EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8080} --no-access-log"]
