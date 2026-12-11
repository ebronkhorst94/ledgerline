import json
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from pgvector.psycopg import register_vector

from ledgerline.agent.loop import Agent
from ledgerline.agent.prompt import load_prompt
from ledgerline.agent.runlog import PgRunLog
from ledgerline.config import get_settings
from ledgerline.db import conninfo
from ledgerline.dbt_metadata.loader import load_project
from ledgerline.embeddings.factory import build_embedder
from ledgerline.guardrails.sql_guard import SqlGuard
from ledgerline.llm.client import ToolCall
from ledgerline.tools.model_schema import ModelSchemaTool
from ledgerline.tools.registry import ToolRegistry
from ledgerline.tools.run_sql import PgSqlExecutor, RunSqlTool
from ledgerline.tools.search_docs import SearchDocsTool, pg_search
from tests.fakes import FakeLLM, text_turn, tool_turn

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[2]
SQL = "select count(*) from analytics.customers"


@pytest.fixture
def conns() -> Iterator[dict[str, psycopg.Connection]]:
    s = get_settings()
    out = {
        role: psycopg.connect(conninfo(s, role), autocommit=True)
        for role in ("agent_ro", "rag_rw", "app_rw")
    }
    register_vector(out["rag_rw"])
    yield out
    for c in out.values():
        c.close()


def test_full_run_writes_one_row(conns: dict[str, psycopg.Connection]) -> None:
    s = get_settings()
    registry = ToolRegistry(
        [
            SearchDocsTool(pg_search(conns["rag_rw"], build_embedder(s), s.embed_model)),
            ModelSchemaTool(load_project(ROOT / s.dbt_target_dir)),
            RunSqlTool(
                PgSqlExecutor(conns["agent_ro"]), SqlGuard(load_project(ROOT / s.dbt_target_dir))
            ),
        ]
    )
    llm = FakeLLM(
        [
            tool_turn(ToolCall(id="t1", name="search_docs", input={"query": "customers"})),
            tool_turn(
                ToolCall(id="t2", name="get_model_schema", input={"model_name": "customers"})
            ),
            tool_turn(ToolCall(id="t3", name="run_sql", input={"sql": SQL})),
            tool_turn(ToolCall(id="t4", name="run_sql", input={"sql": "select 1"})),
            text_turn(
                json.dumps(
                    {
                        "answer": "There are N customers.",
                        "assumptions": ["all time"],
                        "confidence": "high",
                        "sql": "SELECT count(*)\nFROM analytics.customers",
                    }
                )
            ),
        ]
    )
    agent = Agent(
        llm=llm,
        tools=registry,
        system=load_prompt("system.v2", ROOT / "prompts"),
        prompt_version="system.v2",
        run_log=PgRunLog(conns["app_rw"]),
        max_steps=8,
        max_tokens=40_000,
        max_seconds=120,
    )

    r = agent.run("How many customers are there?")

    assert r.stop_reason == "final_answer", r.error
    assert r.sql_matches is True
    assert r.answer == "There are N customers."
    assert r.sql == SQL
    assert r.result is not None and r.result.row_count == 1
    assert r.result.columns[0].type == "number"
    observations = [m["content"][0] for m in llm.calls[4] if m["role"] == "user"][1:]
    assert [o["is_error"] for o in observations] == [False, False, False, False]

    with conns["app_rw"].cursor() as cur:
        cur.execute(
            "select count(*), min(stop_reason), min(steps), min(prompt_version), "
            "min(final_sql), bool_and((answer->>'sql_matches')::boolean), "
            "bool_and((answer->>'cost_unknown')::boolean), "
            "min(answer->>'confidence'), min((answer->'assumptions')::text) "
            "from ops.agent_runs where run_id = %s",
            (r.run_id,),
        )
        row = cur.fetchone()
    assert row == (1, "final_answer", 5, "system.v2", SQL, True, False, "high", '["all time"]')
