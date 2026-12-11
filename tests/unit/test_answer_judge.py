import json
from collections.abc import Callable
from pathlib import Path

import httpx2
import pytest
from pydantic import SecretStr

from ledgerline.config import Settings
from ledgerline.guardrails.judge import (
    JevAnswerJudge,
    UnavailableJudge,
    build_answer_judge,
    confidence_for,
)
from ledgerline.jev import JevClient
from ledgerline.response.schema import Column, QueryResult

Handler = Callable[[httpx2.Request], httpx2.Response]
PROMPTS = Path(__file__).resolve().parents[2] / "prompts"

RESULT = QueryResult(
    columns=[Column(name="store", type="text"), Column(name="revenue", type="number")],
    rows=[["Brooklyn", 1200.5], ["Chicago", 900.0]],
    row_count=2,
    truncated=False,
    display="category",
)

CHECK = QueryResult(
    columns=[Column(name="n", type="number")],
    rows=[[0]],
    row_count=1,
    truncated=False,
    display="single_value",
)


def _noul(p: float) -> Handler:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            json={
                "model": "jev-1.14.0",
                "answers": {"answers_question": {"type": "noul", "noul": p}},
                "usage": {"input_tokens": 700, "output_tokens": 1},
            },
        )

    return handler


def _judge(handler: Handler) -> JevAnswerJudge:
    client = JevClient("k", transport=httpx2.MockTransport(handler), max_retries=0)
    return JevAnswerJudge(client, "Does the answer answer the question?")


def test_sends_question_answer_sql_and_result_as_state() -> None:
    seen: list[httpx2.Request] = []
    respond = _noul(0.9)

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return respond(request)

    _judge(handler).judge(
        "Revenue by store?",
        "Brooklyn led with $1,200.50.",
        ["all time"],
        "select store, sum(x) as revenue from analytics.orders group by 1",
        RESULT,
        ["How many stores?", "Which is biggest?", "Opened when?", "Revenue by store?"],
        [
            ("select count(*) as n from analytics.orders where location_id is null", CHECK),
            ("select store, sum(x) as revenue from analytics.orders group by 1", RESULT),
        ],
    )

    body = json.loads(seen[0].content)
    assert body["state"] == {
        "question": "Revenue by store?",
        "earlier_questions": ["Which is biggest?", "Opened when?", "Revenue by store?"],
        "answer": "Brooklyn led with $1,200.50.",
        "assumptions": ["all time"],
        "sql": "select store, sum(x) as revenue from analytics.orders group by 1",
        "result": {
            "columns": ["store", "revenue"],
            "rows": [["Brooklyn", 1200.5], ["Chicago", 900.0]],
            "row_count": 2,
            "truncated": False,
        },
        "supporting_queries": [
            {
                "sql": "select count(*) as n from analytics.orders where location_id is null",
                "result": {"columns": ["n"], "rows": [[0]], "row_count": 1, "truncated": False},
            }
        ],
    }
    question = body["questions"]["answers_question"]
    assert question["type"] == "noul"
    assert set(question["criteria"]) == {"true", "false"}


def test_long_results_are_cut_and_marked_truncated() -> None:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return _noul(0.9)(request)

    many = RESULT.model_copy(update={"rows": [["s", i] for i in range(100)], "row_count": 100})
    _judge(handler).judge("q", "a", [], "select 1", many)
    result = json.loads(seen[0].content)["state"]["result"]
    assert len(result["rows"]) == 30
    assert result["truncated"] is True


@pytest.mark.parametrize(
    ("p", "label"), [(0.97, "high"), (0.8, "high"), (0.79, "medium"), (0.5, "medium"), (0.2, "low")]
)
def test_score_maps_to_label(p: float, label: str) -> None:
    verdict = _judge(_noul(p)).judge("q", "a", [], None, None)
    assert (verdict.score, verdict.confidence, verdict.error) == (p, label, None)
    assert confidence_for(p) == label


def test_jev_failure_gives_no_confidence() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("slow", request=request)

    verdict = _judge(handler).judge("q", "a", [], None, None)
    assert (verdict.score, verdict.confidence) == (None, None)
    assert verdict.error is not None and verdict.error.startswith("timeout")


def test_build_off_returns_none() -> None:
    assert build_answer_judge(Settings(_env_file=None, answer_judge="off")) is None  # type: ignore[call-arg]


def test_build_without_key_is_unavailable() -> None:
    judge = build_answer_judge(Settings(_env_file=None, typesafe_api_key=None))  # type: ignore[call-arg]
    assert isinstance(judge, UnavailableJudge)
    assert judge.judge("q", "a", [], None, None).error is not None


def test_build_with_key_uses_jev_labelled_answer_judge() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        typesafe_api_key=SecretStr("k"),
        prompts_dir=PROMPTS,
    )
    judge = build_answer_judge(settings)
    assert isinstance(judge, JevAnswerJudge)
    assert judge._client._caller == "answer_judge"


def test_supporting_queries_keep_the_newest_and_cut_rows() -> None:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return _noul(0.9)(request)

    many = RESULT.model_copy(update={"rows": [["s", i] for i in range(40)], "row_count": 40})
    queries = [(f"select {i}", many) for i in range(10)]
    _judge(handler).judge("q", "a", [], "select 9", many, [], queries)
    supporting = json.loads(seen[0].content)["state"]["supporting_queries"]
    assert [q["sql"] for q in supporting] == [f"select {i}" for i in range(3, 9)]
    assert all(len(q["result"]["rows"]) == 10 and q["result"]["truncated"] for q in supporting)
