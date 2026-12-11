import difflib
from typing import Any

from pydantic import BaseModel, ConfigDict

from ledgerline.dbt_metadata.models import ColumnDoc, DbtProject
from ledgerline.tools.base import ToolError, ToolOutput


class ModelSchemaInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_name: str


def _column(col: ColumnDoc) -> dict[str, Any]:
    out: dict[str, Any] = {"name": col.name}
    if col.data_type:
        out["type"] = col.data_type
    if col.description:
        out["description"] = col.description
    if col.tests:
        out["tests"] = [t.label for t in col.tests]
    return out


class ModelSchemaTool:
    name = "get_model_schema"
    description = (
        "Return the columns, types, descriptions, tests and lineage of one analytics model. "
        "Use it to confirm exact column names before writing SQL."
    )
    input_model = ModelSchemaInput

    def __init__(self, project: DbtProject) -> None:
        self._models = {m.name: m for m in project.models}

    def run(self, args: BaseModel) -> ToolOutput:
        assert isinstance(args, ModelSchemaInput)
        model = self._models.get(args.model_name)
        if model is None:
            message = f"unknown model '{args.model_name}'"
            close = difflib.get_close_matches(args.model_name, self._models, n=5, cutoff=0.5)
            if close:
                message += f"; did you mean: {', '.join(close)}"
            raise ToolError(message)
        data: dict[str, Any] = {"name": model.name}
        if model.description:
            data["description"] = model.description
        data["relation"] = f"analytics.{model.name}"
        data["columns"] = [_column(c) for c in model.columns]
        if model.upstream:
            data["upstream"] = list(model.upstream)
        if model.downstream:
            data["downstream"] = list(model.downstream)
        return ToolOutput(data=data)
