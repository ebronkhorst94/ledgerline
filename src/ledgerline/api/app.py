from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool, PoolTimeout

from ledgerline.api.agent_resources import AgentResources
from ledgerline.api.routes import ask, conversations, corpus
from ledgerline.config import get_settings
from ledgerline.db import conninfo
from ledgerline.guardrails.injection import build_input_guard
from ledgerline.guardrails.judge import build_answer_judge
from ledgerline.llm.client import AnthropicClient
from ledgerline.telemetry import setup_metrics, setup_tracing, shutdown_metrics, shutdown_tracing


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    setup_metrics(settings, "ledgerline-api")
    setup_tracing(settings, "ledgerline-api")
    pool = ConnectionPool(
        conninfo(settings, "app_rw"),
        min_size=1,
        max_size=4,
        timeout=settings.db_pool_timeout_s,
        open=False,
    )
    pool.open(wait=False)
    app.state.pool = pool
    app.state.settings = settings
    app.state.agent_resources = AgentResources(settings)
    app.state.llm = AnthropicClient(settings)
    app.state.input_guard = build_input_guard(settings)
    app.state.answer_judge = build_answer_judge(settings)
    try:
        yield
    finally:
        pool.close()
        shutdown_metrics()
        shutdown_tracing()


app = FastAPI(title="ledgerline", lifespan=lifespan)
app.include_router(corpus.router)
app.include_router(ask.router)
app.include_router(conversations.router)


@app.exception_handler(psycopg.Error)
@app.exception_handler(PoolTimeout)
def database_unavailable(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": "corpus unavailable"})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
