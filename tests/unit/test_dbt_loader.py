from pathlib import Path

import pytest

from ledgerline.dbt_metadata.loader import ArtifactsNotFoundError, _test_doc, load_project
from ledgerline.dbt_metadata.manifest import RawNode, RawTestMetadata
from ledgerline.dbt_metadata.models import DbtProject, ModelDoc


def model(project: DbtProject, name: str) -> ModelDoc:
    return next(m for m in project.models if m.name == name)


def test_loads_models_sorted_with_lineage(project: DbtProject) -> None:
    assert [m.name for m in project.models] == ["customers", "orders", "stg_orders"]
    orders = model(project, "orders")
    assert orders.materialized == "table"
    assert orders.upstream == ("stg_orders",)
    assert orders.downstream == ("customers",)


def test_column_types_come_from_catalog_and_order_by_index(project: DbtProject) -> None:
    cols = {c.name: c for c in model(project, "orders").columns}
    assert cols["order_id"].data_type == "text"
    names = [c.name for c in model(project, "orders").columns]
    assert names[:3] == ["order_id", "status", "customer_id"]
    assert names[-1] == "discount"


def test_manifest_only_column_has_no_type_and_catalog_only_column_is_kept(
    project: DbtProject,
) -> None:
    cols = {c.name: c for c in model(project, "orders").columns}
    assert cols["discount"].data_type is None
    assert cols["legacy_flag"].description == ""


def test_test_labels(project: DbtProject) -> None:
    cols = {c.name: c for c in model(project, "orders").columns}
    assert [t.label for t in cols["order_id"].tests] == ["not_null", "unique"]
    assert [t.label for t in cols["status"].tests] == ["accepted_values: [placed, completed]"]
    assert [t.label for t in cols["customer_id"].tests] == [
        "relationships -> customers.customer_id"
    ]


def test_model_level_and_non_model_tests_are_ignored(project: DbtProject) -> None:
    assert all(
        "expression_is_true" not in t.name
        for c in model(project, "orders").columns
        for t in c.tests
    )


def test_missing_artifacts_lists_every_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ArtifactsNotFoundError) as exc:
        load_project(tmp_path)
    assert exc.value.missing == (tmp_path / "manifest.json", tmp_path / "catalog.json")


def test_upstream_excludes_sources(project: DbtProject) -> None:
    assert model(project, "stg_orders").upstream == ()


def test_two_arg_ref_uses_last_argument() -> None:
    node = RawNode(
        unique_id="test.shop.rel",
        name="rel",
        resource_type="test",
        test_metadata=RawTestMetadata(
            name="relationships",
            kwargs={"to": "ref('pkg', 'orders')", "field": "order_id"},
        ),
    )
    doc = _test_doc(node)
    assert doc is not None
    assert doc.label == "relationships -> orders.order_id"


def test_project_name_comes_from_manifest_metadata(project: DbtProject) -> None:
    assert project.project_name == "shop"
