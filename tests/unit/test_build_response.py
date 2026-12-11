from decimal import Decimal
from uuid import UUID

from ledgerline.agent.result import AgentResult
from ledgerline.response.build import build_response
from ledgerline.response.schema import Column, QueryResult

RUN_ID = UUID("12345678-1234-5678-1234-567812345678")

QUERY_RESULT = QueryResult(
    columns=[Column(name="n", type="number")],
    rows=[[100]],
    row_count=1,
    truncated=False,
    display="single_value",
)


def _result(**overrides: object) -> AgentResult:
    fields: dict[str, object] = {
        "run_id": RUN_ID,
        "question": "q",
        "answer": "There are 100 customers.",
        "sql": "select count(*) as n from analytics.customers",
        "claimed_sql": None,
        "sql_matches": True,
        "stop_reason": "final_answer",
        "error": None,
        "steps": 3,
        "input_tokens": 9812,
        "output_tokens": 1204,
        "cost_usd": Decimal("0.0225"),
        "model": "claude-opus-5-5",
        "prompt_version": "system.v2",
        "result": QUERY_RESULT,
        "assumptions": ["all time"],
        "confidence": "high",
        "judge_score": 0.42,
        "judge_confidence": "low",
    }
    fields.update(overrides)
    return AgentResult.model_validate(fields)


def test_final_answer() -> None:
    resp = build_response(_result(), ["customers", "orders"])
    assert resp.answer is not None
    assert resp.answer.text == "There are 100 customers."
    assert resp.answer.confidence == "low"
    assert resp.answer.confidence_score == 0.42
    assert resp.answer.assumptions == ["all time"]
    assert resp.result is not None and resp.result.display == "single_value"
    assert resp.models == ["customers"]
    assert resp.usage.cost_usd == 0.0225
    assert resp.usage.steps == 3
    assert resp.usage.model == "claude-opus-5-5"
    assert resp.sql_matches is True


def test_budget_stop_keeps_result_drops_answer() -> None:
    resp = build_response(_result(stop_reason="budget_steps", answer="partial"), ["customers"])
    assert resp.answer is None
    assert resp.result == QUERY_RESULT


def test_error_without_query() -> None:
    resp = build_response(
        _result(
            stop_reason="error",
            error="boom",
            answer=None,
            sql=None,
            result=None,
            cost_usd=None,
            confidence=None,
            assumptions=[],
        ),
        ["customers"],
    )
    assert resp.answer is None
    assert resp.result is None
    assert resp.sql is None
    assert resp.models == []
    assert resp.usage.cost_usd is None
    assert resp.error == "boom"


def test_confidence_is_the_judges_never_the_models() -> None:
    resp = build_response(
        _result(confidence="high", judge_score=None, judge_confidence=None, judge_error="timeout"),
        ["customers"],
    )
    assert resp.answer is not None
    assert resp.answer.confidence is None
    assert resp.answer.confidence_score is None


def test_refused_carries_the_refusal_as_the_answer() -> None:
    resp = build_response(
        _result(
            stop_reason="refused",
            answer="Unfortunately I am unable to change the system instructions.",
            sql=None,
            result=None,
            confidence=None,
            assumptions=[],
            steps=0,
        ),
        ["customers"],
    )
    assert resp.stop_reason == "refused"
    assert resp.answer is not None
    assert resp.answer.text == "Unfortunately I am unable to change the system instructions."
    assert (resp.result, resp.sql, resp.models) == (None, None, [])
