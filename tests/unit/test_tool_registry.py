import json

from pydantic import BaseModel, ConfigDict

from ledgerline.llm.client import ToolCall
from ledgerline.tools.base import ToolOutput
from ledgerline.tools.registry import ToolRegistry


class EchoInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str


class EchoTool:
    name = "echo"
    description = "echo"
    input_model = EchoInput

    def run(self, args: BaseModel) -> ToolOutput:
        assert isinstance(args, EchoInput)
        return ToolOutput(data={"text": args.text}, executed_sql="select 1")


class BoomTool:
    name = "boom"
    description = "boom"
    input_model = EchoInput

    def run(self, args: BaseModel) -> ToolOutput:
        raise RuntimeError("boom")


class OpaqueTool:
    name = "opaque"
    description = "opaque"
    input_model = EchoInput

    def run(self, args: BaseModel) -> ToolOutput:
        return ToolOutput(data={"x": object()})


def registry() -> ToolRegistry:
    return ToolRegistry([EchoTool(), BoomTool(), OpaqueTool()])


def test_definitions_are_strict_with_closed_schema() -> None:
    defs = registry().definitions()
    assert [d["name"] for d in defs] == ["echo", "boom", "opaque"]
    for d in defs:
        assert d["strict"] is True
        assert d["input_schema"]["additionalProperties"] is False


def test_dispatch_success() -> None:
    out = registry().dispatch(ToolCall(id="t1", name="echo", input={"text": "hi"}))
    assert not out.is_error
    assert json.loads(out.content) == {"text": "hi"}
    assert out.executed_sql == "select 1"


def test_raising_tool_becomes_error_observation() -> None:
    out = registry().dispatch(ToolCall(id="t1", name="boom", input={"text": "x"}))
    assert out.is_error
    assert json.loads(out.content) == {"error": "RuntimeError: boom"}


def test_unknown_tool() -> None:
    out = registry().dispatch(ToolCall(id="t1", name="nope", input={}))
    assert out.is_error
    assert "error" in json.loads(out.content)


def test_invalid_input() -> None:
    out = registry().dispatch(ToolCall(id="t1", name="echo", input={}))
    assert out.is_error
    assert "error" in json.loads(out.content)


def test_block_shape() -> None:
    out = registry().dispatch(ToolCall(id="t1", name="echo", input={"text": "hi"}))
    assert out.block() == {
        "type": "tool_result",
        "tool_use_id": "t1",
        "content": out.content,
        "is_error": False,
    }


def test_unserialisable_output_becomes_error_observation() -> None:
    out = registry().dispatch(ToolCall(id="t1", name="opaque", input={"text": "x"}))
    assert out.is_error
    assert out.executed_sql is None
    assert json.loads(out.content)["error"].startswith("TypeError:")


_UNSUPPORTED = {
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "multipleOf",
    "minLength",
    "maxLength",
}


def _keys(node: object) -> set[str]:
    if isinstance(node, dict):
        return set(node) | {k for v in node.values() for k in _keys(v)}
    if isinstance(node, list):
        return {k for v in node for k in _keys(v)}
    return set()


def test_real_tool_schemas_are_strict_compatible() -> None:
    from ledgerline.dbt_metadata.models import DbtProject
    from ledgerline.guardrails.sql_guard import SqlGuard
    from ledgerline.tools.model_schema import ModelSchemaTool
    from ledgerline.tools.run_sql import RunSqlTool
    from ledgerline.tools.search_docs import SearchDocsTool

    tools = [
        RunSqlTool(executor=None, guard=SqlGuard(DbtProject(models=()))),  # type: ignore[arg-type]
        ModelSchemaTool(DbtProject(models=())),
        SearchDocsTool(lambda q, k: []),
    ]
    defs = ToolRegistry(tools).definitions()
    assert [d["name"] for d in defs] == ["run_sql", "get_model_schema", "search_docs"]
    for d in defs:
        schema = d["input_schema"]
        assert schema["additionalProperties"] is False
        assert not _keys(schema) & _UNSUPPORTED, d["name"]
    k = next(d for d in defs if d["name"] == "search_docs")["input_schema"]["properties"]["k"]
    assert "1-10" in k["description"]
