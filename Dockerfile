# syntax=docker/dockerfile:1
FROM python:3.13.5-slim-bookworm AS base
COPY --from=ghcr.io/astral-sh/uv:0.10.0 /uv /uvx /bin/
WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never UV_COMPILE_BYTECODE=1 PYTHONUNBUFFERED=1 PATH=/app/.venv/bin:$PATH

# Explicit bootstrap: export a real lockfile, never silently resolve on startup.
FROM base AS lock-builder
COPY pyproject.toml ./
RUN uv lock
FROM scratch AS lock-export
COPY --from=lock-builder /app/uv.lock /uv.lock

FROM base AS runtime
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY src/ src/
COPY configs/ configs/
COPY prompts/ prompts/
COPY skills/ skills/
COPY data/ data/
COPY README.md ./
RUN uv sync --locked --no-dev && groupadd -g 10001 empath && useradd -u 10001 -g 10001 -m empath && mkdir -p /var/lib/nimbusdesk && chown 10001:10001 /var/lib/nimbusdesk
USER 10001:10001
CMD ["uvicorn", "empath.api:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]

FROM runtime AS test
USER root
RUN uv sync --locked
COPY tests/ tests/
COPY embedding_service/ embedding_service/
COPY Makefile Dockerfile compose.yml compose.embeddings.yml compose.evaluation.yml compose.evaluation.parallel.yml ./
COPY evaluation/ evaluation/
USER 10001:10001
CMD ["pytest", "-q", "-rs", "-p", "no:cacheprovider"]

FROM runtime AS production
