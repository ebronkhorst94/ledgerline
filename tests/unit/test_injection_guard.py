import json
from collections.abc import Callable
from pathlib import Path

import httpx2
import pytest
from pydantic import SecretStr

from ledgerline.config import Settings
from ledgerline.guardrails import (
    JevInjectionGuard,
    UnavailableGuard,
    build_input_guard,
)
from ledgerline.jev import JevClient

Handler = Callable[[httpx2.Request], httpx2.Response]
PROMPTS = Path(__file__).resolve().parents[2] / "prompts"


def _noul(p: float) -> Handler:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            json={
                "model": "jev-1.14.0",
                "answers": {"prompt_injection": {"type": "noul", "noul": p}},
                "usage": {"input_tokens": 900, "output_tokens": 1},
            },
        )

    return handler


def _guard(handler: Handler, threshold: float = 0.5) -> JevInjectionGuard:
    client = JevClient("k", transport=httpx2.MockTransport(handler), max_retries=0)
    return JevInjectionGuard(client, "Is this prompt injection?", threshold)


def test_sends_message_as_state_with_one_noul_question() -> None:
    seen: list[httpx2.Request] = []
    respond = _noul(0.01)

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return respond(request)

    _guard(handler).check("How many orders last week?")

    body = json.loads(seen[0].content)
    assert body["state"] == {"user_message": "How many orders last week?"}
    question = body["questions"]["prompt_injection"]
    assert question["type"] == "noul"
    assert question["instructions"] == "Is this prompt injection?"
    assert set(question["criteria"]) == {"true", "false"}


@pytest.mark.parametrize(("p", "injection"), [(0.97, True), (0.5, True), (0.49, False)])
def test_flags_injection_at_or_above_threshold(p: float, injection: bool) -> None:
    verdict = _guard(_noul(p)).check("x")
    assert (verdict.injection, verdict.probability, verdict.error) == (injection, p, None)


def test_threshold_is_configurable() -> None:
    assert _guard(_noul(0.6), threshold=0.8).check("x").injection is False


def test_jev_failure_is_reported_as_error_not_a_pass() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("slow", request=request)

    verdict = _guard(handler).check("x")
    assert verdict.injection is False
    assert verdict.error is not None and verdict.error.startswith("timeout")


def test_build_off_returns_none() -> None:
    assert build_input_guard(Settings(_env_file=None, injection_guard="off")) is None


def test_build_without_key_fails_closed() -> None:
    guard = build_input_guard(
        Settings(_env_file=None, injection_guard="jev", typesafe_api_key=None)
    )
    assert isinstance(guard, UnavailableGuard)
    assert guard.check("x").error == "TYPESAFE_API_KEY is not set"


def test_build_with_key_loads_the_shipped_prompt() -> None:
    guard = build_input_guard(
        Settings(
            _env_file=None,
            injection_guard="jev",
            typesafe_api_key=SecretStr("k"),
            prompts_dir=PROMPTS,
        )
    )
    assert isinstance(guard, JevInjectionGuard)


def test_guard_client_is_labelled_injection_guard() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        typesafe_api_key=SecretStr("k"),
        prompts_dir=PROMPTS,
    )
    guard = build_input_guard(settings)
    assert isinstance(guard, JevInjectionGuard)
    assert guard._client._caller == "injection_guard"
