import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Protocol
from uuid import UUID

from anthropic import transform_schema
from pydantic import BaseModel

from ledgerline.response.schema import QueryResult


class ToolError(Exception):
    """Message is shown to the model."""


class ToolOutput(BaseModel):
    data: Any
    executed_sql: str | None = None
    result: QueryResult | None = None


class Tool(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def description(self) -> str: ...

    @property
    def input_model(self) -> type[BaseModel]: ...

    def run(self, args: BaseModel) -> ToolOutput: ...


def tool_definition(tool: Tool) -> dict[str, Any]:
    return {
        "name": tool.name,
        "description": tool.description,
        "input_schema": transform_schema(tool.input_model.model_json_schema()),
        "strict": True,
    }


def _default(value: Any) -> Any:
    if isinstance(value, Decimal | UUID):
        return str(value)
    if isinstance(value, date | datetime):
        return value.isoformat()
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def to_json(value: Any) -> str:
    return json.dumps(value, default=_default)
