import json
from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from pydantic import SecretStr

from ledgerline.config import Settings
from ledgerline.jev import Choice, JevClient, JevError, Noul, Score

Handler = Callable[[httpx2.Request], httpx2.Response]

_ANSWERS = {
    "billing": {"type": "noul", "noul": 0.2},
    "tone": {
        "type": "choice",
        "choice": "calm",
        "confidence": 0.7,
        "probabilities": {"angry": 0.15, "calm": 0.8, "excited": 0.05},
    },
    "urgency": {
        "type": "score",
        "score": 1.7,
        "confidence": 0.55,
        "legend": {"0": "Can wait", "1": "This week", "2": "Today"},
        "probabilities": {"0": 0.1, "1": 0.1, "2": 0.8},
    },
}


def _ok(answers: dict[str, Any]) -> httpx2.Response:
    return httpx2.Response(
        200,
        json={"model": "jev-1.14.0", "answers": answers, "usage": {"input_tokens": 120}},
        headers={"x-typesafe-request-id": "req-1"},
    )


def _client(handler: Handler, **kwargs: Any) -> JevClient:
    return JevClient("test-key", transport=httpx2.MockTransport(handler), **kwargs)


def test_ask_sends_questions_and_normalises_all_three_types() -> None:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return _ok(_ANSWERS)

    with _client(handler) as jev:
        res = jev.ask(
            "I was charged twice.",
            {
                "billing": Noul(instructions="Is this about billing?"),
                "tone": Choice(criteria={"angry": None, "calm": None, "excited": None}),
                "urgency": Score(criteria=["Can wait", "This week", "Today"]),
            },
        )

    request = seen[0]
    body = json.loads(request.content)
    assert request.url.path == "/v1/systemone"
    assert request.headers["authorization"] == "Bearer test-key"
    assert body["model"] == "jev-latest"
    assert body["state"] == "I was charged twice."
    assert {name: q["type"] for name, q in body["questions"].items()} == {
        "billing": "noul",
        "tone": "choice",
        "urgency": "score",
    }

    assert res.model == "jev-1.14.0"
    assert res.request_id == "req-1"
    assert (res.usage.input_tokens, res.usage.output_tokens) == (120, 0)
    assert res.latency_ms >= 0

    billing = res["billing"]
    assert (billing.type, billing.value) == ("noul", False)
    assert billing.confidence == pytest.approx(0.8)
    assert billing.probabilities == pytest.approx({"true": 0.2, "false": 0.8})

    tone = res["tone"]
    assert (tone.type, tone.value, tone.confidence) == ("choice", "calm", 0.7)
    assert tone.probabilities["calm"] == 0.8

    urgency = res["urgency"]
    assert (urgency.type, urgency.value, urgency.confidence) == ("score", 1.7, 0.55)
    assert urgency.probabilities == {"0": 0.1, "1": 0.1, "2": 0.8}
    assert urgency.legend == {"0": "Can wait", "1": "This week", "2": "Today"}


def test_model_override_per_call() -> None:
    models: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        models.append(json.loads(request.content)["model"])
        return _ok({"q": {"type": "noul", "noul": 0.9}})

    with _client(handler, model="jev-1.13.0") as jev:
        jev.ask("x", {"q": Noul(instructions="?")})
        jev.ask("x", {"q": Noul(instructions="?")}, model="jev-1.14.0")
    assert models == ["jev-1.13.0", "jev-1.14.0"]


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        (400, "invalid_request"),
        (401, "auth"),
        (422, "invalid_request"),
        (429, "rate_limited"),
        (529, "overloaded"),
        (500, "server"),
    ],
)
def test_http_errors_map_to_kinds(status: int, kind: str) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(status, json={"detail": "nope"})

    with _client(handler, max_retries=0) as jev, pytest.raises(JevError) as err:
        jev.ask("x", {"q": Noul(instructions="?")})
    assert (err.value.kind, err.value.status) == (kind, status)


def test_timeout_maps_to_timeout() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("slow", request=request)

    with _client(handler, max_retries=0) as jev, pytest.raises(JevError) as err:
        jev.ask("x", {"q": Noul(instructions="?")})
    assert err.value.kind == "timeout"


def test_connection_error_maps_to_connection() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("refused", request=request)

    with _client(handler, max_retries=0) as jev, pytest.raises(JevError) as err:
        jev.ask("x", {"q": Noul(instructions="?")})
    assert err.value.kind == "connection"


def test_retries_once_on_rate_limit_then_succeeds() -> None:
    calls: list[int] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx2.Response(
                429, json={"detail": "slow down"}, headers={"retry-after-ms": "1"}
            )
        return _ok({"q": {"type": "noul", "noul": 0.9}})

    with _client(handler, max_retries=1, timeout_s=5.0) as jev:
        assert jev.ask("x", {"q": Noul(instructions="?")})["q"].value is True
    assert len(calls) == 2


def test_empty_questions_rejected_without_a_request() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise AssertionError("no request expected")

    with _client(handler) as jev, pytest.raises(JevError) as err:
        jev.ask("x", {})
    assert err.value.kind == "invalid_request"


def test_missing_api_key_is_a_config_error() -> None:
    with pytest.raises(JevError) as err:
        JevClient.from_settings(Settings(_env_file=None, typesafe_api_key=None))
    assert err.value.kind == "config"


def test_from_settings_uses_env_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "env-key")
    monkeypatch.setenv("TYPESAFE_BASE_URL", "https://jev.example.test")
    monkeypatch.setenv("TYPESAFE_DEFAULT_MODEL", "jev-preview")
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return _ok({"q": {"type": "noul", "noul": 0.5}})

    settings = Settings(_env_file=None)
    assert settings.typesafe_api_key == SecretStr("env-key")
    with JevClient.from_settings(settings, transport=httpx2.MockTransport(handler)) as jev:
        jev.ask("x", {"q": Noul(instructions="?")})

    assert seen[0].url.host == "jev.example.test"
    assert seen[0].headers["authorization"] == "Bearer env-key"
    assert json.loads(seen[0].content)["model"] == "jev-preview"


def test_missing_request_id_header_is_none() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            json={"model": "m", "answers": {"q": {"type": "noul", "noul": 0.9}}, "usage": {}},
        )

    with _client(handler) as jev:
        assert jev.ask("x", {"q": Noul(instructions="?")}).request_id is None
