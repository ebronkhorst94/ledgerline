from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from ledgerline.response.schema import Confidence, QueryResult, StopReason

__all__ = ["AgentResult", "StopReason"]


class AgentResult(BaseModel):
    run_id: UUID
    question: str
    answer: str | None
    sql: str | None
    claimed_sql: str | None
    sql_matches: bool | None
    stop_reason: StopReason
    error: str | None
    steps: int
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal | None
    model: str | None
    prompt_version: str
    duration_s: float = 0.0
    result: QueryResult | None = None
    assumptions: list[str] = []
    confidence: Confidence | None = None
    """The model's self-rating; logged only. The UI shows the judge's verdict."""
    judge_score: float | None = None
    judge_confidence: Confidence | None = None
    judge_error: str | None = None
    trace_id: str | None = None
    """OTel trace of this run (32 hex chars); None when tracing is off."""
