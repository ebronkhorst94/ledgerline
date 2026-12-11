from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from typesafe_sdk import Choice, Noul, Score

Question = Noul | Choice | Score
QuestionType = Literal["noul", "choice", "score"]


class JevAnswer(BaseModel):
    """One answer, same shape for every question type.

    value: bool for noul (P(yes) >= 0.5), chosen option for choice, expected level for score.
    confidence: max(p, 1 - p) for noul, Jev's confidence otherwise.
    probabilities: keys "true"/"false" for noul, option names for choice, level index for score.
    """

    model_config = ConfigDict(frozen=True)

    type: QuestionType
    value: bool | str | float
    confidence: float
    probabilities: dict[str, float]
    legend: dict[str, Any] | None = None


class JevUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0


class JevResponse(BaseModel):
    model: str
    answers: dict[str, JevAnswer]
    usage: JevUsage
    latency_ms: float
    request_id: str | None = None
    cost_usd: Decimal | None = None

    def __getitem__(self, name: str) -> JevAnswer:
        return self.answers[name]
