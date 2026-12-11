from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel

from ledgerline.llm.client import ToolCall
from ledgerline.response.schema import QueryResult
from ledgerline.tools.base import Tool, ToolError, to_json, tool_definition


class ToolOutcome(BaseModel):
    tool_use_id: str
    content: str
    is_error: bool
    executed_sql: str | None = None
    result: QueryResult | None = None

    def block(self) -> dict[str, Any]:
        return {
            "type": "tool_result",
            "tool_use_id": self.tool_use_id,
            "content": self.content,
            "is_error": self.is_error,
        }


class ToolRegistry:
    def __init__(self, tools: Sequence[Tool]) -> None:
        self._tools = {t.name: t for t in tools}

    def definitions(self) -> list[dict[str, Any]]:
        return [tool_definition(t) for t in self._tools.values()]

    def dispatch(self, call: ToolCall) -> ToolOutcome:
        def error(message: str) -> ToolOutcome:
            return ToolOutcome(
                tool_use_id=call.id,
                content=to_json({"error": message}),
                is_error=True,
                executed_sql=None,
            )

        tool = self._tools.get(call.name)
        if tool is None:
            return error(f"unknown tool: {call.name}")
        try:
            args = tool.input_model.model_validate(call.input)
            output = tool.run(args)
            content = to_json(output.data)
        except ToolError as e:
            return error(str(e))
        except Exception as e:
            return error(f"{type(e).__name__}: {e}")
        return ToolOutcome(
            tool_use_id=call.id,
            content=content,
            is_error=False,
            executed_sql=output.executed_sql,
            result=output.result,
        )
