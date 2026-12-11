from decimal import Decimal
from uuid import uuid4

import psycopg

from ledgerline.agent.loop import Agent
from ledgerline.agent.result import AgentResult
from ledgerline.agent.runlog import RunLog
from ledgerline.config import Settings
from ledgerline.dbt_metadata.models import DbtProject
from ledgerline.embeddings.base import Embedder
from ledgerline.guardrails.injection import InputGuard
from ledgerline.guardrails.judge import AnswerJudge
from ledgerline.guardrails.sql_guard import SqlGuard
from ledgerline.llm.client import LLMClient
from ledgerline.tools.model_schema import ModelSchemaTool
from ledgerline.tools.registry import ToolRegistry
from ledgerline.tools.run_sql import PgSqlExecutor, RunSqlTool
from ledgerline.tools.search_docs import SearchDocsTool, pg_search


def build_agent(
    settings: Settings,
    *,
    llm: LLMClient,
    project: DbtProject,
    embedder: Embedder,
    system: str,
    agent_ro: psycopg.Connection,
    rag_rw: psycopg.Connection,
    run_log: RunLog,
    input_guard: InputGuard | None = None,
    answer_judge: AnswerJudge | None = None,
) -> Agent:
    tools = ToolRegistry(
        [
            SearchDocsTool(
                pg_search(rag_rw, embedder, settings.embed_model, settings.retrieval_candidates),
                default_k=settings.search_docs_default_k,
                max_k=settings.search_docs_max_k,
            ),
            ModelSchemaTool(project),
            RunSqlTool(
                PgSqlExecutor(agent_ro, settings.sql_statement_timeout_ms),
                SqlGuard(project),
                max_rows=settings.sql_max_rows,
            ),
        ]
    )
    return Agent(
        llm=llm,
        tools=tools,
        system=system,
        prompt_version=settings.prompt_version,
        run_log=run_log,
        max_steps=settings.agent_max_steps,
        max_tokens=settings.agent_max_tokens,
        max_seconds=settings.agent_max_seconds,
        input_guard=input_guard,
        answer_judge=answer_judge,
        min_call_seconds=settings.llm_min_call_seconds,
        history_max_turns=settings.history_max_turns,
        history_max_rows=settings.history_max_rows,
    )


def error_result(question: str, prompt_version: str, error: str) -> AgentResult:
    return AgentResult(
        run_id=uuid4(),
        question=question,
        answer=None,
        sql=None,
        claimed_sql=None,
        sql_matches=None,
        stop_reason="error",
        error=error,
        steps=0,
        input_tokens=0,
        output_tokens=0,
        cost_usd=Decimal(0),
        model=None,
        prompt_version=prompt_version,
    )
