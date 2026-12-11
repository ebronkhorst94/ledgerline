import pytest

from ledgerline.dbt_metadata.models import DbtProject
from ledgerline.tools.base import ToolError
from ledgerline.tools.model_schema import ModelSchemaInput, ModelSchemaTool


def test_known_model(project: DbtProject) -> None:
    out = ModelSchemaTool(project).run(ModelSchemaInput(model_name="customers"))
    expected = next(m for m in project.models if m.name == "customers")
    assert out.data["relation"] == "analytics.customers"
    assert [c["name"] for c in out.data["columns"]] == [c.name for c in expected.columns]
    assert all("tests" not in c or c["tests"] for c in out.data["columns"])


def test_column_tests_use_labels(project: DbtProject) -> None:
    out = ModelSchemaTool(project).run(ModelSchemaInput(model_name="orders"))
    by_name = {c["name"]: c for c in out.data["columns"]}
    assert "unique" in by_name["order_id"]["tests"]


def test_unknown_suggests(project: DbtProject) -> None:
    with pytest.raises(ToolError, match="customers"):
        ModelSchemaTool(project).run(ModelSchemaInput(model_name="custmers"))


def test_unknown_no_match(project: DbtProject) -> None:
    with pytest.raises(ToolError) as e:
        ModelSchemaTool(project).run(ModelSchemaInput(model_name="zzz"))
    assert "did you mean" not in str(e.value)


def test_empty_descriptions_omitted() -> None:
    from ledgerline.dbt_metadata.models import ColumnDoc, ModelDoc

    model = ModelDoc(
        unique_id="model.x.bare",
        name="bare",
        description="",
        materialized="table",
        upstream=(),
        downstream=(),
        columns=(
            ColumnDoc(name="id", data_type="integer", description="", tests=()),
            ColumnDoc(name="amount", data_type=None, description="Order total.", tests=()),
        ),
    )
    out = ModelSchemaTool(DbtProject(models=(model,))).run(ModelSchemaInput(model_name="bare"))
    assert "description" not in out.data
    assert out.data["columns"] == [
        {"name": "id", "type": "integer"},
        {"name": "amount", "description": "Order total."},
    ]
