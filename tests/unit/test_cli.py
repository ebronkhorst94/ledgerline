from decimal import Decimal
from uuid import UUID

import pytest

from ledgerline import cli
from ledgerline.agent.result import AgentResult
from ledgerline.response.build import build_response
from ledgerline.response.schema import AskResponse, Column, QueryResult

RUN_ID = UUID("12345678-1234-5678-1234-567812345678")


def _result(**overrides: object) -> AgentResult:
    fields: dict[str, object] = {
        "run_id": RUN_ID,
        "question": "q",
        "answer": "There are 100 customers.",
        "sql": "select count(*) from analytics.customers",
        "claimed_sql": None,
        "sql_matches": None,
        "stop_reason": "final_answer",
        "error": None,
        "steps": 3,
        "input_tokens": 9812,
        "output_tokens": 1204,
        "cost_usd": Decimal("0.0634"),
        "model": "claude-opus-5-5",
        "prompt_version": "system.v2",
        "assumptions": ["all time", "excludes test accounts"],
        "confidence": "medium",
        "judge_score": 0.93,
        "judge_confidence": "high",
        "result": QueryResult(
            columns=[Column(name="n", type="number")],
            rows=[[100]],
            row_count=1,
            truncated=False,
            display="single_value",
        ),
    }
    fields.update(overrides)
    return AgentResult.model_validate(fields)


def _response(**overrides: object) -> AskResponse:
    return build_response(_result(**overrides), ["customers"])


def test_format_final_answer() -> None:
    assert cli.format_response(_response()).splitlines() == [
        "Answer:  There are 100 customers.",
        "Assumptions:",
        "  - all time",
        "  - excludes test accounts",
        "Confidence: high (0.93, judged by Jev)",
        "Display: single_value",
        "Models:  customers",
        "SQL:     select count(*) from analytics.customers",
        "Steps:   3   Stop: final_answer   Tokens: 9,812 in / 1,204 out   Cost: $0.0634",
        f"Run:     {RUN_ID}",
    ]


def test_format_no_answer_unknown_cost() -> None:
    out = cli.format_response(
        _response(
            answer=None,
            sql=None,
            stop_reason="error",
            cost_usd=None,
            error="boom",
            result=None,
            confidence=None,
            assumptions=[],
        )
    ).splitlines()
    assert out[0] == "Answer:  (no answer)"
    assert "Assumptions:" not in out
    assert "SQL:     -" in out
    assert "Models:  -" in out
    assert "Error:   boom" in out
    assert any(line.endswith("Cost: unknown") and "Stop: error" in line for line in out)


def test_empty_question_exits_2(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise AssertionError("client constructed")

    monkeypatch.setattr(cli, "AnthropicClient", boom)
    assert cli.main(["   "]) == 2


def test_invalid_settings_exit_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("AGENT_MAX_STEPS", "abc")
    assert cli.main(["how many customers?"]) == 2
    assert "run failed:" in capsys.readouterr().err
