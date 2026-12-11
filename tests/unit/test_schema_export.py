import json
from pathlib import Path

from ledgerline.response.export import EXAMPLES_FILE, SCHEMA_FILE, export
from ledgerline.response.schema import AskResponse


def test_export_is_deterministic(tmp_path: Path) -> None:
    first, second = tmp_path / "a", tmp_path / "b"
    export(first)
    export(second)
    for name in (SCHEMA_FILE, EXAMPLES_FILE):
        assert (first / name).read_bytes() == (second / name).read_bytes()


def test_schema_has_defs(tmp_path: Path) -> None:
    export(tmp_path)
    schema = json.loads((tmp_path / SCHEMA_FILE).read_text())
    assert schema["title"] == "AskResponse"
    assert {"QueryResult", "Answer", "RunUsage"} <= set(schema["$defs"])


def test_examples_validate_and_cover_stop_reasons(tmp_path: Path) -> None:
    export(tmp_path)
    examples = json.loads((tmp_path / EXAMPLES_FILE).read_text())
    responses = [AskResponse.model_validate(example) for example in examples]
    assert [r.stop_reason for r in responses] == ["final_answer", "budget_steps", "error"]
    final, budget, error = responses
    assert final.answer is not None
    assert final.result is not None and final.result.display == "single_value"
    assert budget.answer is None and budget.result is not None
    assert error.result is None and error.error is not None


def test_response_schema_allows_unknown_fields(tmp_path: Path) -> None:
    export(tmp_path)
    schema = json.loads((tmp_path / SCHEMA_FILE).read_text())
    assert "additionalProperties" not in schema
    for name, definition in schema["$defs"].items():
        assert "additionalProperties" not in definition, name
    examples = json.loads((tmp_path / EXAMPLES_FILE).read_text())
    extended = {**examples[0], "future_field": 1}
    extended["usage"] = {**extended["usage"], "future_field": 1}
    assert AskResponse.model_validate(extended).run_id
