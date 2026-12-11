import pytest
from pydantic import SecretStr, ValidationError

from ledgerline.config import Settings
from ledgerline.db import conninfo

_AGENT_ENV = (
    "AGENT_RO_PASSWORD",
    "LLM_MODEL",
    "LLM_EFFORT",
    "LLM_MAX_TOKENS",
    "LLM_MAX_RETRIES",
    "LLM_REFUSAL_FALLBACK",
    "AGENT_MAX_STEPS",
    "AGENT_MAX_TOKENS",
    "AGENT_MAX_SECONDS",
    "PROMPT_VERSION",
)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in _AGENT_ENV:
        monkeypatch.delenv(name, raising=False)


def test_agent_defaults() -> None:
    s = Settings(_env_file=None)
    assert (s.llm_model, s.llm_effort, s.agent_max_steps, s.agent_max_tokens) == (
        "claude-opus-5-5",
        "medium",
        8,
        40000,
    )
    assert s.agent_max_seconds == 120
    assert s.prompt_version == "system.v3" and s.llm_refusal_fallback is True


def test_conninfo_agent_ro() -> None:
    s = Settings(_env_file=None, agent_ro_password=SecretStr("pw"))
    assert "user=agent_ro password=pw" in conninfo(s, "agent_ro")


def test_conninfo_agent_ro_missing_password() -> None:
    with pytest.raises(ValueError, match="AGENT_RO_PASSWORD"):
        conninfo(Settings(_env_file=None), "agent_ro")


@pytest.mark.parametrize("field", ["agent_max_steps", "agent_max_tokens", "agent_max_seconds"])
@pytest.mark.parametrize("value", [0, -1])
def test_agent_budgets_must_be_positive(field: str, value: int) -> None:
    with pytest.raises(ValidationError, match=field):
        Settings(_env_file=None, **{field: value})  # type: ignore[arg-type]
