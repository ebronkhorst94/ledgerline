FROM python:3.12-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.9.17 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PATH=/app/.venv/bin:$PATH
WORKDIR /app

FROM base AS api
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --extra fastembed --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev --extra fastembed
COPY prompts ./prompts
EXPOSE 8080
CMD ["uvicorn", "ledgerline.api.app:app", "--host", "0.0.0.0", "--port", "8080"]

FROM base AS ingest
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --extra fastembed --extra openai --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev --extra fastembed --extra openai
ENTRYPOINT ["python", "-m", "ledgerline.ingest"]

FROM base AS dev
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --all-groups --all-extras --no-install-project
COPY src ./src
RUN uv sync --frozen --all-groups --all-extras
