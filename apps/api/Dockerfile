FROM python:3.12-slim-bookworm AS builder

COPY --from=ghcr.io/astral-sh/uv:0.5.31 /uv /uvx /bin/

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY apps/api/pyproject.toml apps/api/uv.lock* /app/
RUN uv sync --no-install-project --no-dev

COPY apps/api/src /app/src
COPY apps/api/data /app/data
COPY apps/api/alembic.ini /app/alembic.ini
COPY apps/api/alembic /app/alembic
RUN uv sync --no-dev

FROM python:3.12-slim-bookworm AS runtime

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_CACHE_DIR=/tmp/uv-cache \
    PATH="/app/.venv/bin:$PATH"

COPY --from=ghcr.io/astral-sh/uv:0.5.31 /uv /uvx /bin/
COPY --from=builder /app /app

RUN mkdir -p /var/lib/aegispm/blobs /contracts /tmp/uv-cache && \
    groupadd -r aegis && useradd -m -r -g aegis aegis && \
    chown -R aegis:aegis /var/lib/aegispm /app /tmp/uv-cache

USER aegis
EXPOSE 8000
CMD ["uvicorn", "aegispm.main:app", "--host", "0.0.0.0", "--port", "8000"]
