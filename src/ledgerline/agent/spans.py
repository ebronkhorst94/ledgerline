from decimal import Decimal
from typing import Any

from opentelemetry import trace
from opentelemetry.trace import Span, StatusCode

from ledgerline.agent.result import AgentResult
from ledgerline.guardrails.injection import InjectionVerdict
from ledgerline.guardrails.judge import AnswerVerdict
from ledgerline.llm.client import LLMResponse
from ledgerline.telemetry.tracing import text
from ledgerline.tools.registry import ToolOutcome

tracer = trace.get_tracer("ledgerline.agent")


def run_started(span: Span, question: str, prompt_version: str, history_turns: int) -> None:
    span.set_attribute("ledgerline.question", text(question))
    span.set_attribute("ledgerline.prompt_version", prompt_version)
    span.set_attribute("ledgerline.history_turns", history_turns)


def run_finished(span: Span, result: AgentResult) -> None:
    attrs: dict[str, Any] = {
        "ledgerline.run_id": str(result.run_id),
        "ledgerline.stop_reason": result.stop_reason,
        "ledgerline.steps": result.steps,
        "gen_ai.usage.input_tokens": result.input_tokens,
        "gen_ai.usage.output_tokens": result.output_tokens,
        "ledgerline.duration_s": round(result.duration_s, 3),
        "ledgerline.cost_unknown": result.cost_usd is None,
    }
    optional: dict[str, Any] = {
        "gen_ai.response.model": result.model,
        "ledgerline.cost_usd": _usd(result.cost_usd),
        "ledgerline.answer": text(result.answer) if result.answer else None,
        "ledgerline.assumptions": text(result.assumptions) if result.assumptions else None,
        "ledgerline.sql": result.sql,
        "ledgerline.claimed_sql": result.claimed_sql,
        "ledgerline.sql_matches": result.sql_matches,
        "ledgerline.self_confidence": result.confidence,
        "ledgerline.judge.score": result.judge_score,
        "ledgerline.judge.confidence": result.judge_confidence,
        "ledgerline.judge.error": result.judge_error,
        "ledgerline.error": result.error,
    }
    span.set_attributes(attrs | {k: v for k, v in optional.items() if v is not None})
    if result.stop_reason == "error":
        span.set_status(StatusCode.ERROR, result.error or "error")


def input_guard(span: Span, verdict: InjectionVerdict) -> None:
    decision = "error" if verdict.error else "blocked" if verdict.injection else "allowed"
    span.set_attribute("ledgerline.guard.decision", decision)
    span.set_attribute("ledgerline.guard.latency_ms", round(verdict.latency_ms, 1))
    if verdict.probability is not None:
        span.set_attribute("ledgerline.guard.p_injection", round(verdict.probability, 4))
    if verdict.threshold is not None:
        span.set_attribute("ledgerline.guard.threshold", verdict.threshold)
    if verdict.error:
        span.set_attribute("ledgerline.guard.error", verdict.error)
        span.set_status(StatusCode.ERROR, verdict.error)


def answer_judge(span: Span, verdict: AnswerVerdict) -> None:
    span.set_attribute("ledgerline.judge.latency_ms", round(verdict.latency_ms, 1))
    if verdict.score is not None:
        span.set_attribute("ledgerline.judge.score", round(verdict.score, 4))
    if verdict.confidence is not None:
        span.set_attribute("ledgerline.judge.confidence", verdict.confidence)
    if verdict.error:
        span.set_attribute("ledgerline.judge.error", verdict.error)
        span.set_status(StatusCode.ERROR, verdict.error)


def llm_step(
    span: Span, step: int, step_input: Any, response: LLMResponse, cost: Decimal | None
) -> None:
    u = response.usage
    decision = (
        "call tools: " + ", ".join(c.name for c in response.tool_calls)
        if response.tool_calls
        else "final answer"
        if response.stop_reason == "end_turn"
        else f"stopped: {response.stop_reason}"
    )
    attrs: dict[str, Any] = {
        "gen_ai.operation.name": "chat",
        "gen_ai.system": "anthropic",
        "gen_ai.response.model": response.model,
        "gen_ai.response.finish_reasons": [response.stop_reason],
        "gen_ai.usage.input_tokens": u.input_tokens,
        "gen_ai.usage.output_tokens": u.output_tokens,
        "gen_ai.usage.cache_read_input_tokens": u.cache_read_input_tokens,
        "gen_ai.usage.cache_creation_input_tokens": u.cache_creation_input_tokens,
        "ledgerline.step": step,
        "ledgerline.input": text(step_input),
        "ledgerline.decision": decision,
        "ledgerline.cost_unknown": cost is None,
    }
    if cost is not None:
        attrs["ledgerline.cost_usd"] = float(cost)
    if response.tool_calls:
        attrs["ledgerline.tool_calls"] = text([c.model_dump() for c in response.tool_calls])
    if response.text:
        attrs["ledgerline.output"] = text(response.text)
    thought = [b for b in response.content if _block_type(b) == "thinking"]
    attrs["ledgerline.thought"] = bool(thought)
    reasoning = "\n\n".join(t for b in thought if (t := _field(b, "thinking")))
    if reasoning:
        attrs["ledgerline.reasoning"] = text(reasoning)
    span.set_attributes(attrs)


def tool_call(span: Span, name: str, call_id: str, args: dict[str, Any]) -> None:
    span.set_attribute("gen_ai.operation.name", "execute_tool")
    span.set_attribute("gen_ai.tool.name", name)
    span.set_attribute("gen_ai.tool.call.id", call_id)
    span.set_attribute("ledgerline.tool.input", text(args))


def tool_result(span: Span, outcome: ToolOutcome, seconds: float) -> None:
    span.set_attribute("ledgerline.tool.is_error", outcome.is_error)
    span.set_attribute("ledgerline.tool.output", text(outcome.content))
    span.set_attribute("ledgerline.tool.duration_ms", round(seconds * 1000, 1))
    if outcome.executed_sql:
        span.set_attribute("ledgerline.sql", outcome.executed_sql)
    if outcome.result is not None:
        span.set_attribute("ledgerline.tool.row_count", outcome.result.row_count)
    if outcome.is_error:
        span.set_status(StatusCode.ERROR, text(outcome.content))


def _usd(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def _block_type(block: Any) -> Any:
    return _field(block, "type")


def _field(block: Any, name: str) -> Any:
    """Content blocks are SDK objects from the API, dicts in replayed history."""
    return block.get(name) if isinstance(block, dict) else getattr(block, name, None)
