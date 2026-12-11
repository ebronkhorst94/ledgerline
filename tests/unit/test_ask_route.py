import json
import logging
from collections.abc import Iterator, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from ledgerline.agent.events import EventSink, ToolCalled, ToolFinished, ToolStarted
from ledgerline.agent.history import PriorTurn
from ledgerline.agent.result import AgentResult, StopReason
from ledgerline.api.agent_resources import AgentResources
from ledgerline.api.app import app
from ledgerline.api.deps import (
    AgentRunner,
    get_agent_runner,
    get_conversation_store,
    make_runner,
)
from ledgerline.config import Settings
from ledgerline.guardrails.injection import GuardUnavailableError
from ledgerline.response.schema import AskResponse, Column, QueryResult
from tests.fakes import FakeEmbedder, FakeLLM, InMemoryConversationStore, text_turn
from tests.sse import done_body, sse_events

FIXTURE_DIR = Path(__file__).parent.parent / "fixtures" / "dbt"


def agent_result(question: str, stop_reason: StopReason = "final_answer") -> AgentResult:
    final = stop_reason == "final_answer"
    return AgentResult(
        run_id=uuid4(),
        question=question,
        answer="There are 100 customers." if final else None,
        sql="select count(*) from analytics.customers" if final else None,
        claimed_sql=None,
        sql_matches=None,
        stop_reason=stop_reason,
        error=None if final else "boom",
        steps=3,
        input_tokens=300,
        output_tokens=30,
        cost_usd=Decimal("0.01"),
        model="claude-opus-5-5",
        prompt_version="system.v2",
        result=QueryResult(
            columns=[Column(name="count", type="number")],
            rows=[[100]],
            row_count=1,
            truncated=False,
            display="single_value",
        )
        if final
        else None,
        assumptions=["all time"] if final else [],
        confidence="high" if final else None,
    )


class FakeRunner:
    def __init__(self, stop_reason: StopReason = "final_answer") -> None:
        self.stop_reason = stop_reason
        self.questions: list[str] = []
        self.histories: list[list[PriorTurn]] = []

    def __call__(
        self,
        question: str,
        on_event: EventSink | None = None,
        history: Sequence[PriorTurn] = (),
    ) -> tuple[AgentResult, Sequence[str]]:
        self.questions.append(question)
        self.histories.append(list(history))
        if on_event is not None:
            on_event(ToolStarted(id="t1", name="run_sql"))
            on_event(ToolCalled(id="t1", name="run_sql", input={"sql": "select 1"}))
            on_event(
                ToolFinished(
                    id="t1",
                    name="run_sql",
                    is_error=False,
                    summary="1 row",
                    detail="{}",
                    duration_ms=42,
                )
            )
        return agent_result(question, self.stop_reason), ["customers", "orders"]


@pytest.fixture
def store() -> InMemoryConversationStore:
    return InMemoryConversationStore()


@pytest.fixture
def client(store: InMemoryConversationStore) -> Iterator[TestClient]:
    app.dependency_overrides[get_conversation_store] = lambda: store
    yield TestClient(app)
    app.dependency_overrides.clear()


def use(runner: AgentRunner) -> None:
    app.dependency_overrides[get_agent_runner] = lambda: runner


def test_ask_returns_ask_response(client: TestClient) -> None:
    runner = FakeRunner()
    use(runner)
    r = client.post("/ask", json={"question": "  How many customers?  "})
    assert r.status_code == 200
    body = AskResponse.model_validate(done_body(r))
    assert body.stop_reason == "final_answer"
    assert body.models == ["customers"]
    assert body.result is not None and body.result.display == "single_value"
    assert runner.questions == ["How many customers?"]


def test_blank_question_422_without_running(client: TestClient) -> None:
    runner = FakeRunner()
    use(runner)
    assert client.post("/ask", json={"question": "   "}).status_code == 422
    assert runner.questions == []


def test_too_long_question_422(client: TestClient) -> None:
    runner = FakeRunner()
    use(runner)
    assert client.post("/ask", json={"question": "x" * 2001}).status_code == 422
    assert client.post("/ask", json={"question": " " + "x" * 2000 + " "}).status_code == 200
    assert len(runner.questions) == 1


def test_error_stop_still_200(client: TestClient) -> None:
    use(FakeRunner(stop_reason="error"))
    r = client.post("/ask", json={"question": "anything"})
    assert r.status_code == 200
    body = AskResponse.model_validate(done_body(r))
    assert body.stop_reason == "error" and body.error == "boom" and body.answer is None


def test_connection_failure_503(client: TestClient) -> None:
    def down(
        question: str, on_event: EventSink | None = None, history: Sequence[PriorTurn] = ()
    ) -> tuple[AgentResult, Sequence[str]]:
        raise psycopg.OperationalError("down")

    use(down)
    r = client.post("/ask", json={"question": "anything"})
    assert r.status_code == 503
    assert r.json() == {"detail": "database unavailable"}


class FakeConn:
    def __init__(self, role: str, fail_writes: bool) -> None:
        self.role = role
        self.fail_writes = fail_writes
        self.closed = False

    def __enter__(self) -> "FakeConn":
        return self

    def __exit__(self, *exc: object) -> None:
        self.closed = True

    def transaction(self) -> Any:
        if self.fail_writes:
            raise psycopg.OperationalError("run log down")
        raise AssertionError("unexpected write")


class FakeConnect:
    def __init__(self, fail_writes: bool = False) -> None:
        self.fail_writes = fail_writes
        self.opened: list[FakeConn] = []

    def __call__(self, role: str) -> FakeConn:
        conn = FakeConn(role, self.fail_writes)
        self.opened.append(conn)
        return conn


def final_llm() -> FakeLLM:
    payload = {"answer": "42.", "assumptions": [], "confidence": "high", "sql": None}
    return FakeLLM([text_turn(json.dumps(payload))])


def real_runner(connect: FakeConnect) -> AgentRunner:
    settings = Settings(dbt_target_dir=FIXTURE_DIR, prompts_dir=Path("prompts"))
    resources = AgentResources(settings, embedder_factory=lambda _: FakeEmbedder())
    return make_runner(settings, resources, final_llm(), connect=connect)  # type: ignore[arg-type]


def test_run_log_failure_still_returns_answer(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    use(real_runner(FakeConnect(fail_writes=True)))
    with caplog.at_level(logging.ERROR):
        r = client.post("/ask", json={"question": "anything"})
    assert r.status_code == 200
    body = AskResponse.model_validate(done_body(r))
    assert body.stop_reason == "final_answer"
    assert body.answer is not None and body.answer.text == "42."
    assert "run log" in caplog.text


def test_connections_opened_per_request_and_closed() -> None:
    connect = FakeConnect(fail_writes=True)
    real_runner(connect)("anything")
    assert sorted(c.role for c in connect.opened) == ["agent_ro", "app_rw", "rag_rw"]
    assert all(c.closed for c in connect.opened)


def test_ask_streams_answer_then_done(client: TestClient) -> None:
    use(real_runner(FakeConnect(fail_writes=True)))
    with client.stream("POST", "/ask", json={"question": "anything"}) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        # no-transform stops proxies (Next's gzip) from buffering the stream
        assert "no-transform" in r.headers["cache-control"]
        events = sse_events(r.read().decode())
    names = [name for name, _ in events]
    assert names[:2] == ["conversation", "step_started"]
    assert names[-1] == "done"
    streamed = "".join(data["text"] for name, data in events if name == "answer_delta")
    assert streamed == "42."
    done = AskResponse.model_validate(events[-1][1]["response"])
    assert done.answer is not None and done.answer.text == "42."


def test_unexpected_runner_error_is_failed_event(client: TestClient) -> None:
    def broken(
        question: str, on_event: EventSink | None = None, history: Sequence[PriorTurn] = ()
    ) -> tuple[AgentResult, Sequence[str]]:
        raise RuntimeError("kaboom")

    use(broken)
    r = client.post("/ask", json={"question": "anything"})
    assert r.status_code == 200
    assert sse_events(r.text)[-1] == (
        "failed",
        {"type": "failed", "status": 500, "detail": "kaboom"},
    )


def test_first_question_opens_conversation_and_saves_turn(
    client: TestClient, store: InMemoryConversationStore
) -> None:
    use(FakeRunner())
    conversation_id = uuid4()
    r = client.post(
        "/ask", json={"question": "Top customers?", "conversation_id": str(conversation_id)}
    )
    events = sse_events(r.text)
    assert events[0] == (
        "conversation",
        {
            "type": "conversation",
            "conversation_id": str(conversation_id),
            "title": "Top customers?",
        },
    )
    saved = store.conversations[conversation_id]
    assert [t.question for t in saved.turns] == ["Top customers?"]
    assert saved.turns[0].response.run_id == UUID(done_body(r)["run_id"])
    tool = saved.turns[0].tools[0]
    assert (tool.name, tool.input, tool.summary, tool.duration_ms) == (
        "run_sql",
        {"sql": "select 1"},
        "1 row",
        42,
    )


def test_omitted_conversation_id_starts_a_new_one(
    client: TestClient, store: InMemoryConversationStore
) -> None:
    use(FakeRunner())
    r = client.post("/ask", json={"question": "anything"})
    conversation_id = UUID(sse_events(r.text)[0][1]["conversation_id"])
    assert list(store.conversations) == [conversation_id]


def test_follow_up_gets_earlier_turns_as_history(client: TestClient) -> None:
    runner = FakeRunner()
    use(runner)
    body = {"question": "How many customers?", "conversation_id": str(uuid4())}
    client.post("/ask", json=body)
    client.post("/ask", json={**body, "question": "And per store?"})
    assert runner.histories[0] == []
    (prior,) = runner.histories[1]
    assert prior.question == "How many customers?"
    assert prior.answer == "There are 100 customers."
    assert prior.sql == "select count(*) from analytics.customers"
    assert prior.result is not None and prior.result.rows == [[100]]


def test_conversation_store_down_is_503(store: InMemoryConversationStore) -> None:
    failing = InMemoryConversationStore(fail=psycopg.OperationalError("down"))
    app.dependency_overrides[get_conversation_store] = lambda: failing
    runner = FakeRunner()
    use(runner)
    try:
        r = TestClient(app).post("/ask", json={"question": "anything"})
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 503
    assert runner.questions == []


def test_list_and_get_conversations(client: TestClient) -> None:
    use(FakeRunner())
    first, second = uuid4(), uuid4()
    client.post("/ask", json={"question": "First", "conversation_id": str(first)})
    client.post("/ask", json={"question": "Second", "conversation_id": str(second)})

    listed = client.get("/conversations").json()
    assert [c["title"] for c in listed] == ["Second", "First"]

    one = client.get(f"/conversations/{first}").json()
    assert one["title"] == "First"
    assert [t["question"] for t in one["turns"]] == ["First"]
    assert one["turns"][0]["response"]["answer"]["text"] == "There are 100 customers."

    assert client.get(f"/conversations/{uuid4()}").status_code == 404
    assert client.get("/conversations?limit=0").status_code == 422


def test_guard_unavailable_is_503_and_saves_no_turn(
    client: TestClient, store: InMemoryConversationStore
) -> None:
    def jev_down(
        question: str, on_event: EventSink | None = None, history: Sequence[PriorTurn] = ()
    ) -> tuple[AgentResult, Sequence[str]]:
        raise GuardUnavailableError("timeout: slow")

    use(jev_down)
    r = client.post("/ask", json={"question": "anything"})
    assert r.status_code == 503
    assert r.json() == {"detail": "safety check unavailable"}
    assert all(c.turns == [] for c in store.conversations.values())
