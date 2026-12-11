from typing import Any, cast

import httpx2
import psycopg
import pytest
from pydantic import ValidationError

from ledgerline.agent.factory import build_agent
from ledgerline.agent.history import PriorTurn, history_messages
from ledgerline.agent.loop import Agent
from ledgerline.config import Settings
from ledgerline.dbt_metadata.models import DbtProject
from ledgerline.guardrails.judge import JevAnswerJudge, JudgeLimits, confidence_for
from ledgerline.jev import JevClient
from ledgerline.response.schema import Column, QueryResult
from ledgerline.tools.registry import ToolRegistry
from ledgerline.tools.run_sql import RunSqlInput, RunSqlTool
from ledgerline.tools.search_docs import SearchDocsTool
from tests.fakes import FakeEmbedder, FakeLLM, FakeRunLog
from tests.unit.test_agent_loop import CountingTool, final
from tests.unit.test_run_sql import GUARD, RecordingExecutor


def rows(n: int) -> QueryResult:
    return QueryResult(
        columns=[Column(name="c", type="text")],
        rows=[[f"c{i}"] for i in range(n)],
        row_count=n,
        truncated=False,
        display="table",
    )


def test_defaults_are_unchanged() -> None:
    s = Settings(_env_file=None)
    assert (s.sql_statement_timeout_ms, s.sql_max_rows) == (5000, 100)
    assert (s.history_max_turns, s.history_max_rows, s.llm_min_call_seconds) == (8, 50, 10)
    assert (s.search_docs_default_k, s.search_docs_max_k, s.retrieval_candidates) == (6, 10, 20)
    assert (s.judge_high_threshold, s.judge_medium_threshold) == (0.8, 0.5)
    assert (s.llm_backoff_base_s, s.llm_backoff_max_s, s.llm_retry_after_max_s) == (0.5, 8, 60)
    assert (s.db_pool_timeout_s, s.embed_timeout_s) == (2, 30)


def test_read_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SQL_STATEMENT_TIMEOUT_MS", "15000")
    monkeypatch.setenv("SQL_MAX_ROWS", "250")
    s = Settings(_env_file=None)
    assert (s.sql_statement_timeout_ms, s.sql_max_rows) == (15000, 250)


@pytest.mark.parametrize(
    "bad",
    [
        {"judge_high_threshold": 0.4, "judge_medium_threshold": 0.6},
        {"search_docs_default_k": 8, "search_docs_max_k": 5},
        {"llm_backoff_base_s": 10, "llm_backoff_max_s": 1},
        {"sql_statement_timeout_ms": 0},
    ],
)
def test_inconsistent_limits_rejected(bad: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **bad)


def test_run_sql_row_limit() -> None:
    ex = RecordingExecutor(rows=[(i,) for i in range(5)])
    out = RunSqlTool(ex, GUARD, max_rows=3).run(
        RunSqlInput(sql="select customer_id from analytics.customers")
    )
    assert ex.calls[0][1] == 4
    assert out.result is not None and (out.result.row_count, out.result.truncated) == (3, True)


def test_history_limits() -> None:
    turns = [
        PriorTurn(question=f"q{i}", answer="a", sql="s", result=rows(5), stop_reason="final_answer")
        for i in range(4)
    ]
    messages = history_messages(turns, max_turns=2, max_rows=1)
    assert [m["content"] for m in messages[::2]] == ["q2", "q3"]
    assert '["c0"]' in messages[1]["content"] and '["c1"]' not in messages[1]["content"]
    assert history_messages(turns, max_turns=0) == []


def test_min_call_seconds() -> None:
    llm = FakeLLM([final()])
    Agent(
        llm=llm,
        tools=ToolRegistry([CountingTool()]),
        system="s",
        prompt_version="v",
        run_log=FakeRunLog(),
        max_steps=8,
        max_tokens=40_000,
        max_seconds=5,
        min_call_seconds=30,
    ).run("q")
    assert llm.timeouts == [30]


def test_search_docs_k_bounds() -> None:
    seen: list[int] = []
    tool = SearchDocsTool(lambda q, k: seen.append(k) or [], default_k=3, max_k=4)
    tool.run(tool.input_model.model_validate({"query": "x"}))
    assert seen == [3]
    assert tool.input_model.model_json_schema()["properties"]["k"]["maximum"] == 4
    with pytest.raises(ValidationError):
        tool.input_model.model_validate({"query": "x", "k": 5})


def test_confidence_cutoffs() -> None:
    assert [confidence_for(p, high=0.9, medium=0.7) for p in (0.95, 0.8, 0.6)] == [
        "high",
        "medium",
        "low",
    ]


def test_judge_evidence_limits() -> None:
    sent: list[bytes] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request.content)
        answer = {"answers_question": {"type": "noul", "noul": 0.85}}
        return httpx2.Response(
            200, json={"model": "jev-1", "answers": answer, "usage": {"input_tokens": 1}}
        )

    client = JevClient("k", transport=httpx2.MockTransport(handler), max_retries=0)
    limits = JudgeLimits(high=0.9, max_rows=2, max_earlier=1, max_supporting=1)
    verdict = JevAnswerJudge(client, "i", limits).judge(
        "q", "a", [], "main", rows(5), ["e1", "e2"], [("s1", rows(1)), ("s2", rows(1))]
    )
    body = sent[0].decode()
    assert verdict.confidence == "medium"
    assert '"c1"' in body and '"c2"' not in body.split("supporting_queries")[0]
    assert '"e2"' in body and '"e1"' not in body
    assert '"s2"' in body and '"s1"' not in body


def test_factory_applies_settings() -> None:
    s = Settings(_env_file=None, sql_max_rows=77, search_docs_max_k=4, search_docs_default_k=2)
    conn = cast(psycopg.Connection, object())
    agent = build_agent(
        s,
        llm=FakeLLM([final()]),
        project=DbtProject(models=()),
        embedder=FakeEmbedder(),
        system="s",
        agent_ro=conn,
        rag_rw=conn,
        run_log=FakeRunLog(),
    )
    defs = {d["name"]: d for d in agent._tools.definitions()}
    assert "up to 77 rows" in defs["run_sql"]["description"]
    # strict tool schemas drop numeric bounds; the model reads them from the description
    assert "1-4" in defs["search_docs"]["input_schema"]["properties"]["k"]["description"]
