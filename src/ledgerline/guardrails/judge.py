import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import BaseModel
from typesafe_sdk import NoulCriteria

from ledgerline.agent.prompt import load_prompt
from ledgerline.config import Settings
from ledgerline.guardrails.injection import record_decision
from ledgerline.jev import JevClient, JevError, Noul
from ledgerline.response.schema import Confidence, QueryResult

CALLER = "answer_judge"
QUESTION_NAME = "answers_question"
# P(answer is correct) cut-offs for the label shown in the UI
HIGH = 0.8
MEDIUM = 0.5
MAX_ROWS = 30
MAX_EARLIER = 3
# other queries the agent ran (checks, lookups), newest kept
MAX_SUPPORTING = 6
MAX_SUPPORTING_ROWS = 10

_CRITERIA: NoulCriteria = {
    "true": "The answer correctly and directly answers the question, and every figure or "
    "claim in it is supported by the SQL result.",
    "false": "The answer misses or changes the question, states figures not supported by the "
    "result, relies on SQL that computes something else, or guesses without evidence.",
}

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class JudgeLimits:
    """Confidence cut-offs and how much evidence Jev is shown."""

    high: float = HIGH
    medium: float = MEDIUM
    max_rows: int = MAX_ROWS
    max_earlier: int = MAX_EARLIER
    max_supporting: int = MAX_SUPPORTING
    max_supporting_rows: int = MAX_SUPPORTING_ROWS

    @classmethod
    def from_settings(cls, settings: Settings) -> "JudgeLimits":
        return cls(
            high=settings.judge_high_threshold,
            medium=settings.judge_medium_threshold,
            max_rows=settings.judge_max_rows,
            max_earlier=settings.judge_max_earlier,
            max_supporting=settings.judge_max_supporting,
            max_supporting_rows=settings.judge_max_supporting_rows,
        )


class AnswerVerdict(BaseModel):
    """Jev's judgement of a final answer; score is P(answer is correct)."""

    score: float | None = None
    confidence: Confidence | None = None
    latency_ms: float = 0.0
    error: str | None = None


class AnswerJudge(Protocol):
    def judge(
        self,
        question: str,
        answer: str,
        assumptions: Sequence[str],
        sql: str | None,
        result: QueryResult | None,
        earlier_questions: Sequence[str] = (),
        queries: Sequence[tuple[str, QueryResult]] = (),
    ) -> AnswerVerdict: ...


def confidence_for(score: float, high: float = HIGH, medium: float = MEDIUM) -> Confidence:
    if score >= high:
        return "high"
    return "medium" if score >= medium else "low"


def _result_state(result: QueryResult | None, max_rows: int = MAX_ROWS) -> dict[str, Any] | None:
    if result is None:
        return None
    return {
        "columns": [c.name for c in result.columns],
        "rows": result.rows[:max_rows],
        "row_count": result.row_count,
        "truncated": result.truncated or result.row_count > max_rows,
    }


def _supporting_state(
    queries: Sequence[tuple[str, QueryResult]], main_sql: str | None, limits: JudgeLimits
) -> list[dict[str, Any]]:
    others = [(sql, res) for sql, res in queries if sql != main_sql]
    kept = others[-limits.max_supporting :] if limits.max_supporting else []
    return [
        {"sql": sql, "result": _result_state(res, limits.max_supporting_rows)} for sql, res in kept
    ]


class JevAnswerJudge:
    def __init__(
        self, client: JevClient, instructions: str, limits: JudgeLimits | None = None
    ) -> None:
        self._client = client
        self._question = Noul(instructions=instructions, criteria=_CRITERIA)
        self._limits = limits or JudgeLimits()

    def judge(
        self,
        question: str,
        answer: str,
        assumptions: Sequence[str],
        sql: str | None,
        result: QueryResult | None,
        earlier_questions: Sequence[str] = (),
        queries: Sequence[tuple[str, QueryResult]] = (),
    ) -> AnswerVerdict:
        lim = self._limits
        earlier = list(earlier_questions[-lim.max_earlier :]) if lim.max_earlier else []
        state = {
            "question": question,
            "earlier_questions": earlier,
            "answer": answer,
            "assumptions": list(assumptions),
            "sql": sql,
            "result": _result_state(result, lim.max_rows),
            "supporting_queries": _supporting_state(queries, sql, lim),
        }
        try:
            res = self._client.ask(state, {QUESTION_NAME: self._question})
        except JevError as e:
            logger.warning("answer judge failed (%s): %s", e.kind, e)
            record_decision("answer", "jev", "error")
            return AnswerVerdict(error=f"{e.kind}: {e}")
        score = res[QUESTION_NAME].probabilities["true"]
        verdict = AnswerVerdict(
            score=score,
            confidence=confidence_for(score, lim.high, lim.medium),
            latency_ms=res.latency_ms,
        )
        record_decision("answer", "jev", verdict.confidence or "error")
        logger.info("answer judge: p=%.3f latency_ms=%.0f", score, res.latency_ms)
        return verdict


class UnavailableJudge:
    """Configured on but cannot run: answers are shown with no confidence, never the model's."""

    def __init__(self, reason: str) -> None:
        self._reason = reason

    def judge(
        self,
        question: str,
        answer: str,
        assumptions: Sequence[str],
        sql: str | None,
        result: QueryResult | None,
        earlier_questions: Sequence[str] = (),
        queries: Sequence[tuple[str, QueryResult]] = (),
    ) -> AnswerVerdict:
        record_decision("answer", "unavailable", "error")
        return AnswerVerdict(error=self._reason)


def build_answer_judge(settings: Settings) -> AnswerJudge | None:
    if settings.answer_judge == "off":
        return None
    try:
        client = JevClient.from_settings(settings, caller=CALLER)
        instructions = load_prompt(settings.answer_judge_prompt, settings.prompts_dir)
    except (JevError, FileNotFoundError) as e:
        logger.error("answer judge unavailable: %s", e)
        return UnavailableJudge(str(e))
    return JevAnswerJudge(client, instructions, JudgeLimits.from_settings(settings))
