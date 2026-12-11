from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

StopReason = Literal[
    "final_answer", "refused", "budget_steps", "budget_tokens", "budget_time", "error"
]
ColumnType = Literal["number", "text", "date", "timestamp", "boolean", "other"]
Display = Literal["empty", "single_value", "time_series", "category", "table"]
Confidence = Literal["high", "medium", "low"]


class Column(BaseModel):
    name: str
    type: ColumnType


class QueryResult(BaseModel):
    columns: list[Column]
    rows: list[list[str | float | int | bool | None]]
    row_count: int
    truncated: bool
    display: Display


class Answer(BaseModel):
    text: str
    assumptions: list[str]
    confidence: Confidence | None
    """Label from the Jev answer judge; None when it was not judged (refused, judge down)."""
    confidence_score: float | None = None
    """Jev's P(the answer correctly answers the question), 0 to 1."""


class RunUsage(BaseModel):
    steps: int
    input_tokens: int
    output_tokens: int
    cost_usd: float | None
    model: str | None


class AskResponse(BaseModel):
    run_id: UUID
    question: str
    stop_reason: StopReason
    error: str | None
    answer: Answer | None
    result: QueryResult | None
    sql: str | None
    sql_matches: bool | None
    models: list[str]
    usage: RunUsage
    prompt_version: str
    trace_id: str | None = None
    """OTel trace id of the run, for the trace view; None when tracing was off."""


class FinalAnswer(BaseModel):
    """The model's output schema; strict JSON output needs extra="forbid"."""

    model_config = ConfigDict(extra="forbid")

    answer: str
    assumptions: list[str]
    confidence: Confidence
    sql: str | None
