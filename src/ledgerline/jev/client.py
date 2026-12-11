import time
from collections.abc import Mapping
from typing import Literal, Self

import httpx2
import typesafe_sdk as ts
from opentelemetry import trace
from opentelemetry.trace import StatusCode

from ledgerline.config import Settings
from ledgerline.jev.metrics import JevMetrics
from ledgerline.jev.pricing import jev_cost_usd
from ledgerline.jev.schema import JevAnswer, JevResponse, JevUsage, Question

_tracer = trace.get_tracer("ledgerline.jev")

ErrorKind = Literal[
    "config",
    "timeout",
    "connection",
    "auth",
    "rate_limited",
    "overloaded",
    "invalid_request",
    "server",
    "invalid_response",
]

_STATUS_KINDS: dict[int, ErrorKind] = {
    400: "invalid_request",
    401: "auth",
    403: "auth",
    404: "invalid_request",
    413: "invalid_request",
    415: "invalid_request",
    422: "invalid_request",
    429: "rate_limited",
    529: "overloaded",
}


class JevError(Exception):
    def __init__(self, kind: ErrorKind, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.kind = kind
        self.status = status


class JevClient:
    def __init__(
        self,
        api_key: str | None,
        *,
        base_url: str = "https://api.typesafe.ai",
        model: str = "jev-latest",
        timeout_s: float = 1.0,
        max_retries: int = 1,
        transport: httpx2.BaseTransport | None = None,
        caller: str = "unknown",
        metrics: JevMetrics | None = None,
    ) -> None:
        self._model = model
        self._caller = caller
        self._metrics = metrics or JevMetrics()
        if not api_key:
            raise JevError("config", "TYPESAFE_API_KEY is not set")
        try:
            self._sdk = ts.TypeSafeClient(
                api_key=api_key,
                base_url=base_url,
                model=model,
                timeout=timeout_s,
                retry=ts.RetryPolicy(max_retries=max_retries, timeout=timeout_s),
                transport=transport,
            )
        except ts.TypeSafeError as e:
            raise JevError("config", str(e)) from e

    @classmethod
    def from_settings(
        cls,
        settings: Settings,
        transport: httpx2.BaseTransport | None = None,
        *,
        caller: str = "unknown",
    ) -> Self:
        key = settings.typesafe_api_key
        return cls(
            key.get_secret_value() if key else None,
            base_url=settings.typesafe_base_url,
            model=settings.typesafe_default_model,
            timeout_s=settings.jev_timeout_ms / 1000,
            max_retries=settings.jev_max_retries,
            transport=transport,
            caller=caller,
        )

    def ask(
        self,
        state: ts.Content,
        questions: Mapping[str, Question],
        *,
        model: str | None = None,
    ) -> JevResponse:
        if not questions:
            raise JevError("invalid_request", "at least one question is required")
        with _tracer.start_as_current_span(f"jev {self._caller}") as span:
            span.set_attribute("jev.caller", self._caller)
            span.set_attribute("jev.questions", sorted(questions))
            try:
                response = self._ask(state, questions, model)
            except JevError as e:
                span.set_status(StatusCode.ERROR, str(e))
                span.set_attribute("error.type", e.kind)
                raise
            span.set_attribute("gen_ai.response.model", response.model)
            span.set_attribute("gen_ai.usage.input_tokens", response.usage.input_tokens)
            span.set_attribute("gen_ai.usage.output_tokens", response.usage.output_tokens)
            if response.cost_usd is not None:
                span.set_attribute("ledgerline.cost_usd", float(response.cost_usd))
            if response.request_id:
                span.set_attribute("jev.request_id", response.request_id)
            return response

    def _ask(
        self, state: ts.Content, questions: Mapping[str, Question], model: str | None
    ) -> JevResponse:
        started = time.perf_counter()
        try:
            raw = self._sdk.system_one(state, dict(questions), model=model)
            usage = JevUsage(
                input_tokens=raw.usage.input_tokens or 0,
                output_tokens=raw.usage.output_tokens or 0,
            )
            response = JevResponse(
                model=raw.model,
                answers={name: _normalise(name, answer) for name, answer in raw.answers.items()},
                usage=usage,
                latency_ms=(time.perf_counter() - started) * 1000,
                request_id=_request_id(raw),
                cost_usd=jev_cost_usd(usage, raw.model),
            )
        except (ts.TypeSafeError, JevError) as e:
            err = e if isinstance(e, JevError) else _to_jev_error(e)
            self._metrics.record_error(
                model=model or self._model,
                caller=self._caller,
                kind=err.kind,
                seconds=time.perf_counter() - started,
            )
            if err is e:
                raise
            raise err from e
        self._metrics.record_success(
            model=response.model,
            caller=self._caller,
            question_types=[q.type for q in questions.values()],
            usage=usage,
            cost_usd=response.cost_usd,
            seconds=response.latency_ms / 1000,
        )
        return response

    def close(self) -> None:
        self._sdk.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def _normalise(name: str, answer: ts.Answer) -> JevAnswer:
    match answer:
        case ts.NoulAnswer(noul=p):
            return JevAnswer(
                type="noul",
                value=p >= 0.5,
                confidence=max(p, 1 - p),
                probabilities={"true": p, "false": 1 - p},
            )
        case ts.ChoiceAnswer():
            return JevAnswer(
                type="choice",
                value=answer.choice,
                confidence=answer.confidence,
                probabilities=dict(answer.probabilities),
            )
        case ts.ScoreAnswer():
            return JevAnswer(
                type="score",
                value=answer.score,
                confidence=answer.confidence,
                probabilities={str(k): v for k, v in answer.probabilities.items()},
                legend={str(k): v for k, v in answer.legend.items()},
            )
    raise JevError("invalid_response", f"unsupported answer type for {name!r}: {answer.type}")


def _request_id(raw: ts.SystemOneResponse) -> str | None:
    try:
        return raw.request_id
    except ts.TypeSafeError:
        return None


def _to_jev_error(e: ts.TypeSafeError) -> JevError:
    if isinstance(e, ts.TypeSafeAPITimeoutError):
        return JevError("timeout", f"Jev timed out: {e}")
    if isinstance(e, ts.TypeSafeAPIConnectionError):
        return JevError("connection", f"Jev unreachable: {e}")
    if isinstance(e, ts.TypeSafeAPIResponseValidationError):
        return JevError("invalid_response", f"unexpected Jev response: {e}", status=e.status)
    if isinstance(e, ts.TypeSafeAPIError):
        kind = _STATUS_KINDS.get(e.status, "server")
        return JevError(kind, f"Jev HTTP {e.status}: {e}", status=e.status)
    return JevError("invalid_request", str(e))
