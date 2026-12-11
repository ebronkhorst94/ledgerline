import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from ledgerline.api.agent_resources import AgentResources
from ledgerline.api.app import app
from ledgerline.api.deps import ARTIFACTS_MISSING, AgentRunner, get_agent_runner, make_runner
from ledgerline.config import get_settings
from ledgerline.db import conninfo
from ledgerline.llm.client import ToolCall
from tests.fakes import FakeLLM, text_turn, tool_turn
from tests.sse import done_body, sse_events

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("clean_conversations")]

SQL = "select count(*) from analytics.customers"


def scripted_llm() -> FakeLLM:
    return FakeLLM(
        [
            tool_turn(ToolCall(id="t1", name="search_docs", input={"query": "customers"})),
            tool_turn(
                ToolCall(id="t2", name="get_model_schema", input={"model_name": "customers"})
            ),
            tool_turn(ToolCall(id="t3", name="run_sql", input={"sql": SQL})),
            text_turn(
                json.dumps(
                    {
                        "answer": "There are N customers.",
                        "assumptions": [],
                        "confidence": "high",
                        "sql": SQL,
                    }
                )
            ),
        ]
    )


def run_count(run_id: str) -> int:
    with psycopg.connect(conninfo(get_settings(), "app_rw")) as conn:
        row = conn.execute(
            "select count(*) from ops.agent_runs where run_id = %s", (run_id,)
        ).fetchone()
    assert row is not None
    return int(row[0])


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def override(llm: FakeLLM, resources: AgentResources | None = None) -> None:
    def runner(request: Request) -> AgentRunner:
        state = request.app.state
        return make_runner(state.settings, resources or state.agent_resources, llm)

    app.dependency_overrides[get_agent_runner] = runner


def test_ask_runs_agent_and_logs(client: TestClient) -> None:
    llm = scripted_llm()
    override(llm)

    r = client.post("/ask", json={"question": "How many customers are there?"})

    assert r.status_code == 200
    names = [name for name, _ in sse_events(r.text)]
    assert names.count("tool_finished") == 3
    body: dict[str, Any] = done_body(r)
    assert body["stop_reason"] == "final_answer", body["error"]
    assert body["result"]["display"] == "single_value"
    assert body["models"] == ["customers"]
    assert len(llm.calls) == 4
    assert run_count(body["run_id"]) == 1


def test_missing_artifacts_is_logged_error_stop(client: TestClient, tmp_path: Path) -> None:
    llm = scripted_llm()
    settings = get_settings().model_copy(update={"dbt_target_dir": tmp_path / "missing"})
    override(llm, AgentResources(settings))

    r = client.post("/ask", json={"question": "How many customers are there?"})

    assert r.status_code == 200
    body = done_body(r)
    assert body["stop_reason"] == "error"
    assert body["error"] == ARTIFACTS_MISSING
    assert llm.calls == []
    assert run_count(body["run_id"]) == 1


def test_follow_up_is_saved_and_sees_earlier_turn(client: TestClient) -> None:
    conversation_id = str(uuid4())
    llm = scripted_llm()
    override(llm)
    client.post(
        "/ask", json={"question": "How many customers?", "conversation_id": conversation_id}
    )

    follow_up = FakeLLM(
        [
            text_turn(
                json.dumps(
                    {"answer": "Still N.", "assumptions": [], "confidence": "high", "sql": SQL}
                )
            )
        ]
    )
    override(follow_up)
    r = client.post("/ask", json={"question": "And again?", "conversation_id": conversation_id})

    body = done_body(r)
    assert body["sql"] == SQL and body["result"] is not None
    first_message, prior_answer, question = follow_up.calls[0]
    assert first_message["content"] == "How many customers?"
    assert SQL in prior_answer["content"]
    assert question["content"] == "And again?"

    saved = client.get(f"/conversations/{conversation_id}").json()
    assert [t["question"] for t in saved["turns"]] == ["How many customers?", "And again?"]
    assert [t["name"] for t in saved["turns"][0]["tools"]] == [
        "search_docs",
        "get_model_schema",
        "run_sql",
    ]
