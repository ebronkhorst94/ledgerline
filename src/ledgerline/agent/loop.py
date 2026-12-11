import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from pydantic import ValidationError

from ledgerline.agent import spans
from ledgerline.agent.answer import choose_query, sql_matches
from ledgerline.agent.events import (
    AnswerDelta,
    AnswerReset,
    AnswerTextExtractor,
    EventSink,
    StepStarted,
    ToolCalled,
    ToolStarted,
    tool_finished,
)
from ledgerline.agent.history import MAX_ROWS, MAX_TURNS, PriorTurn, history_messages
from ledgerline.agent.result import AgentResult, StopReason
from ledgerline.agent.runlog import RunLog, record_tool_call
from ledgerline.guardrails.injection import REFUSAL_MESSAGE, GuardUnavailableError, InputGuard
from ledgerline.guardrails.judge import AnswerJudge
from ledgerline.llm.client import (
    LLMClient,
    LLMResponse,
    StreamEvent,
    StreamListener,
    TextDelta,
    Usage,
    json_output_format,
)
from ledgerline.llm.pricing import cost_usd
from ledgerline.response.schema import FinalAnswer, QueryResult
from ledgerline.telemetry.tracing import trace_id_hex
from ledgerline.tools.registry import ToolRegistry

_MIN_CALL_TIMEOUT = 10
_RAW_TEXT_LIMIT = 500


@dataclass
class _RunState:
    question: str
    started: float
    run_id: UUID = field(default_factory=uuid4)
    steps: int = 0
    usage: Usage = field(default_factory=Usage)
    cost: Decimal | None = Decimal(0)
    model: str | None = None
    queries: list[tuple[str, QueryResult]] = field(default_factory=list)
    history: Sequence[PriorTurn] = ()
    trace_id: str | None = None


class Agent:
    def __init__(
        self,
        llm: LLMClient,
        tools: ToolRegistry,
        system: str,
        prompt_version: str,
        run_log: RunLog,
        max_steps: int,
        max_tokens: int,
        max_seconds: int,
        clock: Callable[[], float] = time.monotonic,
        input_guard: InputGuard | None = None,
        answer_judge: AnswerJudge | None = None,
        min_call_seconds: int = _MIN_CALL_TIMEOUT,
        history_max_turns: int = MAX_TURNS,
        history_max_rows: int = MAX_ROWS,
    ) -> None:
        self._llm = llm
        self._min_call_seconds = min_call_seconds
        self._history_max_turns = history_max_turns
        self._history_max_rows = history_max_rows
        self._input_guard = input_guard
        self._answer_judge = answer_judge
        self._tools = tools
        self._system = system
        self._prompt_version = prompt_version
        self._run_log = run_log
        self._max_steps = max_steps
        self._max_tokens = max_tokens
        self._max_seconds = max_seconds
        self._clock = clock
        self._output_format = json_output_format(FinalAnswer)

    def run(
        self,
        question: str,
        on_event: EventSink | None = None,
        history: Sequence[PriorTurn] = (),
    ) -> AgentResult:
        with spans.tracer.start_as_current_span("agent.run") as span:
            spans.run_started(span, question, self._prompt_version, len(history))
            state = _RunState(
                question=question,
                started=self._clock(),
                history=history,
                trace_id=trace_id_hex(span),
            )
            result: AgentResult | None = None
            try:
                result = self._loop(state, on_event)
            except GuardUnavailableError as e:
                result = self._result(state, "error", error=f"input guard failed: {e}")
                raise
            except Exception as e:
                result = self._result(state, "error", error=str(e) or type(e).__name__)
            finally:
                if result is None:
                    result = self._result(state, "error", error="interrupted")
                spans.run_finished(span, result)
                self._run_log.record(result)
            return result

    def _loop(self, state: _RunState, on_event: EventSink | None) -> AgentResult:
        if self._input_guard is not None:
            with spans.tracer.start_as_current_span("guard.input") as span:
                verdict = self._input_guard.check(state.question)
                spans.input_guard(span, verdict)
            if verdict.error is not None:
                raise GuardUnavailableError(verdict.error)
            if verdict.injection:
                if on_event is not None:
                    on_event(AnswerDelta(text=REFUSAL_MESSAGE))
                return self._result(state, "refused", answer=REFUSAL_MESSAGE)
        messages = self._initial_messages(state.question, state.history)
        definitions = self._tools.definitions()
        while True:
            listener: StreamListener | None = None
            extractor = AnswerTextExtractor()
            if on_event is not None:
                on_event(StepStarted(step=state.steps + 1))
                listener = self._listener(on_event, extractor)
            step = state.steps + 1
            with spans.tracer.start_as_current_span(f"llm step {step}") as span:
                response = self._llm.complete(
                    messages,
                    definitions,
                    self._system,
                    output_format=self._output_format,
                    timeout=max(self._min_call_seconds, self._max_seconds - self._elapsed(state)),
                    on_event=listener,
                )
                call_cost = self._account(state, response)
                spans.llm_step(span, step, messages[-1]["content"], response, call_cost)
            if on_event is not None and extractor.emitted and response.stop_reason != "end_turn":
                on_event(AnswerReset())
            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "end_turn":
                return self._finish(response, state)
            if response.stop_reason != "tool_use":
                return self._result(state, "error", error=f"model stopped: {response.stop_reason}")
            if not response.tool_calls:
                return self._result(state, "error", error="model stopped: tool_use without calls")
            if state.usage.total >= self._max_tokens:
                return self._result(state, "budget_tokens")
            if state.steps >= self._max_steps:
                return self._result(state, "budget_steps")
            if self._elapsed(state) >= self._max_seconds:
                return self._result(state, "budget_time")

            blocks = []
            for call in response.tool_calls:
                if on_event is not None:
                    on_event(ToolCalled(id=call.id, name=call.name, input=call.input))
                with spans.tracer.start_as_current_span(f"tool {call.name}") as span:
                    spans.tool_call(span, call.name, call.id, call.input)
                    tool_started = self._clock()
                    outcome = self._tools.dispatch(call)
                    tool_seconds = self._clock() - tool_started
                    spans.tool_result(span, outcome, tool_seconds)
                record_tool_call(call.name, outcome.is_error, tool_seconds)
                if on_event is not None:
                    on_event(tool_finished(call.name, outcome, round(tool_seconds * 1000)))
                if (
                    not outcome.is_error
                    and outcome.executed_sql is not None
                    and outcome.result is not None
                ):
                    state.queries.append((outcome.executed_sql, outcome.result))
                blocks.append(outcome.block())
            messages.append({"role": "user", "content": blocks})

    @staticmethod
    def _listener(on_event: EventSink, extractor: AnswerTextExtractor) -> StreamListener:
        def listen(event: StreamEvent) -> None:
            if isinstance(event, TextDelta):
                text = extractor.feed(event.text)
                if text:
                    on_event(AnswerDelta(text=text))
            else:
                on_event(ToolStarted(id=event.id, name=event.name))

        return listen

    def _initial_messages(
        self, question: str, history: Sequence[PriorTurn]
    ) -> list[dict[str, Any]]:
        prior = history_messages(history, self._history_max_turns, self._history_max_rows)
        return [*prior, {"role": "user", "content": question}]

    def _elapsed(self, state: _RunState) -> float:
        return self._clock() - state.started

    def _finish(self, response: LLMResponse, state: _RunState) -> AgentResult:
        try:
            final = FinalAnswer.model_validate_json(response.text)
        except ValidationError:
            raw = response.text[:_RAW_TEXT_LIMIT]
            return self._result(state, "error", error=f"final answer did not match schema: {raw}")
        if not final.answer.strip():
            return self._result(
                state, "error", error="model returned no answer text", claimed_sql=final.sql
            )
        return self._judged(self._result(state, "final_answer", final=final), state)

    def _judged(self, result: AgentResult, state: _RunState) -> AgentResult:
        if self._answer_judge is None or result.answer is None:
            return result
        with spans.tracer.start_as_current_span("guard.answer_judge") as span:
            verdict = self._answer_judge.judge(
                result.question,
                result.answer,
                result.assumptions,
                result.sql,
                result.result,
                [t.question for t in state.history if t.stop_reason == "final_answer"],
                state.queries,
            )
            spans.answer_judge(span, verdict)
        return result.model_copy(
            update={
                "judge_score": verdict.score,
                "judge_confidence": verdict.confidence,
                "judge_error": verdict.error,
                "duration_s": self._elapsed(state),
            }
        )

    @staticmethod
    def _account(state: _RunState, response: LLMResponse) -> Decimal | None:
        state.steps += 1
        state.usage = state.usage + response.usage
        state.model = response.model
        call_cost = cost_usd(response.usage, response.model)
        state.cost = None if state.cost is None or call_cost is None else state.cost + call_cost
        return call_cost

    def _result(
        self,
        state: _RunState,
        stop_reason: StopReason,
        *,
        error: str | None = None,
        final: FinalAnswer | None = None,
        claimed_sql: str | None = None,
        answer: str | None = None,
    ) -> AgentResult:
        claimed = final.sql if final else claimed_sql
        chosen = choose_query(state.queries, claimed) or _earlier_query(state.history, claimed)
        executed, result = chosen if chosen else (None, None)
        u = state.usage
        return AgentResult(
            run_id=state.run_id,
            question=state.question,
            answer=final.answer if final else answer,
            sql=executed,
            claimed_sql=claimed,
            sql_matches=sql_matches(claimed, executed),
            stop_reason=stop_reason,
            error=error,
            steps=state.steps,
            input_tokens=u.input_tokens + u.cache_creation_input_tokens + u.cache_read_input_tokens,
            output_tokens=u.output_tokens,
            cost_usd=state.cost,
            model=state.model,
            prompt_version=self._prompt_version,
            duration_s=self._elapsed(state),
            result=result,
            assumptions=final.assumptions if final else [],
            confidence=final.confidence if final else None,
            trace_id=state.trace_id,
        )


def _earlier_query(
    history: Sequence[PriorTurn], claimed: str | None
) -> tuple[str, QueryResult] | None:
    """A follow-up answered from context cites an earlier query; reuse its rows only on a match."""
    for turn in reversed(history):
        if turn.sql and turn.result and sql_matches(claimed, turn.sql) is True:
            return turn.sql, turn.result
    return None
