from pathlib import Path

import pytest

from ledgerline.agent.prompt import load_prompt

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"


@pytest.mark.parametrize("version", ["system.v1", "system.v2", "system.v3"])
def test_has_five_sections(version: str) -> None:
    text = load_prompt(version, PROMPTS)
    headings = [line for line in text.splitlines() if line.startswith("## ")]
    assert headings == ["## Role", "## Context", "## Tools", "## Rules", "## Output contract"]


@pytest.mark.parametrize("version", ["system.v1", "system.v2", "system.v3"])
def test_names_tools(version: str) -> None:
    text = load_prompt(version, PROMPTS)
    for name in ("search_docs", "get_model_schema", "run_sql", "analytics.", "_cents"):
        assert name in text


def test_v2_output_contract_names_json_fields() -> None:
    text = load_prompt("system.v2", PROMPTS)
    contract = text.split("## Output contract", 1)[1]
    for field in ("answer", "assumptions", "confidence", "sql"):
        assert f"`{field}`" in contract
    assert "```sql" not in text


def test_unknown_version() -> None:
    with pytest.raises(FileNotFoundError, match=r"system\.v99\.md"):
        load_prompt("system.v99", PROMPTS)
