import logging
from decimal import Decimal
from typing import Protocol

import psycopg
from opentelemetry import metrics
from psycopg.types.json import Jsonb

from ledgerline.agent.result import AgentResult

logger = logging.getLogger(__name__)

_meter = metrics.get_meter("ledgerline.agent")
_runs = _meter.create_counter("ledgerline.runs", unit="1", description="Agent runs by stop_reason")
_duration = _meter.create_histogram(
    "ledgerline.run.duration",
    unit="s",
    description="Agent run wall time",
    explicit_bucket_boundaries_advisory=(
        0.5,
        1,
        2,
        3,
        4,
        5,
        6,
        7,
        8,
        9,
        10,
        12,
        15,
        20,
        30,
        45,
        60,
        90,
        120,
    ),
)
_steps = _meter.create_histogram(
    "ledgerline.run.steps",
    unit="1",
    description="LLM calls per run",
    explicit_bucket_boundaries_advisory=(0, 1, 2, 3, 4, 5, 6, 7, 8),
)
_tokens = _meter.create_counter(
    "ledgerline.llm.tokens", unit="1", description="LLM tokens, direction=input|output"
)
_cost = _meter.create_counter("ledgerline.llm.cost_usd", unit="1", description="LLM spend in USD")
_tool_calls = _meter.create_counter(
    "ledgerline.tool.calls", unit="1", description="Tool calls, outcome=ok|error"
)
_tool_duration = _meter.create_histogram(
    "ledgerline.tool.duration",
    unit="s",
    description="Tool call wall time",
    explicit_bucket_boundaries_advisory=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)


def record_tool_call(tool: str, is_error: bool, seconds: float) -> None:
    labels = {"tool": tool, "outcome": "error" if is_error else "ok"}
    _tool_calls.add(1, labels)
    _tool_duration.record(seconds, labels)


class RunLog(Protocol):
    def record(self, result: AgentResult) -> None: ...


class BestEffortRunLog:
    """Logs a failed write instead of raising, so a finished run still returns its answer."""

    def __init__(self, inner: RunLog) -> None:
        self._inner = inner

    def record(self, result: AgentResult) -> None:
        try:
            self._inner.record(result)
        except Exception:
            logger.exception("run log write failed for run %s", result.run_id)


class MetricsRunLog:
    """Records run metrics from each AgentResult, then passes it on."""

    def __init__(self, inner: RunLog) -> None:
        self._inner = inner

    def record(self, result: AgentResult) -> None:
        labels = {"stop_reason": result.stop_reason, "prompt_version": result.prompt_version}
        _runs.add(1, {**labels, "model": result.model or "none"})
        _duration.record(result.duration_s, labels)
        _steps.record(result.steps, labels)
        if result.model:
            _tokens.add(result.input_tokens, {"model": result.model, "direction": "input"})
            _tokens.add(result.output_tokens, {"model": result.model, "direction": "output"})
            if result.cost_usd is not None:
                _cost.add(float(result.cost_usd), {"model": result.model})
        self._inner.record(result)


class PgRunLog:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def record(self, result: AgentResult) -> None:
        answer = {
            "text": result.answer,
            "claimed_sql": result.claimed_sql,
            "sql_matches": result.sql_matches,
            "assumptions": result.assumptions,
            "confidence": result.confidence,
            "judge_score": result.judge_score,
            "judge_confidence": result.judge_confidence,
            "judge_error": result.judge_error,
            "error": result.error,
            "model": result.model,
            "cost_unknown": result.cost_usd is None,
            "trace_id": result.trace_id,
        }
        with self._conn.transaction(), self._conn.cursor() as cur:
            cur.execute(
                """
                insert into ops.agent_runs (
                    run_id, question, prompt_version, stop_reason, steps,
                    input_tokens, output_tokens, cost_usd, final_sql, answer
                ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    result.run_id,
                    result.question,
                    result.prompt_version,
                    result.stop_reason,
                    result.steps,
                    result.input_tokens,
                    result.output_tokens,
                    result.cost_usd if result.cost_usd is not None else Decimal(0),
                    result.sql,
                    Jsonb(answer),
                ),
            )
