import re
from collections import defaultdict
from pathlib import Path

from ledgerline.dbt_metadata.manifest import RawCatalog, RawManifest, RawNode
from ledgerline.dbt_metadata.models import ColumnDoc, DbtProject, ModelDoc, TestDoc

MANIFEST_FILE = "manifest.json"
CATALOG_FILE = "catalog.json"

_REF_ARGS = re.compile(r"ref\(([^)]*)\)")
_QUOTED = re.compile(r"""['"]([^'"]+)['"]""")


class ArtifactsNotFoundError(FileNotFoundError):
    def __init__(self, missing: tuple[Path, ...]) -> None:
        super().__init__(f"dbt artifacts not found: {', '.join(str(p) for p in missing)}")
        self.missing = missing


def _short_name(unique_id: str) -> str:
    return unique_id.rsplit(".", 1)[-1]


def _test_doc(node: RawNode) -> TestDoc | None:
    meta = node.test_metadata
    if meta is None:
        return None
    values = meta.test_kwargs.get("values")
    accepted = tuple(str(v) for v in values) if isinstance(values, list) else None
    to = meta.test_kwargs.get("to")
    call = _REF_ARGS.search(to) if isinstance(to, str) else None
    refs = _QUOTED.findall(call.group(1)) if call else []
    field = meta.test_kwargs.get("field")
    return TestDoc(
        name=meta.name,
        accepted_values=accepted,
        to_model=refs[-1] if refs else None,
        to_field=field if isinstance(field, str) else None,
    )


def _column_tests(manifest: RawManifest) -> dict[tuple[str, str], list[TestDoc]]:
    grouped: dict[tuple[str, str], list[TestDoc]] = defaultdict(list)
    for node in manifest.nodes.values():
        if node.resource_type != "test" or not node.attached_node or not node.column_name:
            continue
        if not node.attached_node.startswith("model."):
            continue
        doc = _test_doc(node)
        if doc is not None:
            grouped[(node.attached_node, node.column_name)].append(doc)
    return grouped


def load_project(target_dir: Path) -> DbtProject:
    paths = (target_dir / MANIFEST_FILE, target_dir / CATALOG_FILE)
    missing = tuple(p for p in paths if not p.is_file())
    if missing:
        raise ArtifactsNotFoundError(missing)
    manifest = RawManifest.model_validate_json(paths[0].read_text())
    catalog = RawCatalog.model_validate_json(paths[1].read_text())
    tests = _column_tests(manifest)

    models: list[ModelDoc] = []
    for node in manifest.nodes.values():
        if node.resource_type != "model":
            continue
        cat_cols = catalog.nodes[node.unique_id].columns if node.unique_id in catalog.nodes else {}
        ordered = sorted(cat_cols, key=lambda c: cat_cols[c].index)
        ordered += [c for c in node.columns if c not in cat_cols]
        columns = tuple(
            ColumnDoc(
                name=name,
                data_type=cat_cols[name].type if name in cat_cols else None,
                description=node.columns[name].description if name in node.columns else "",
                tests=tuple(sorted(tests.get((node.unique_id, name), []), key=lambda t: t.label)),
            )
            for name in ordered
        )
        models.append(
            ModelDoc(
                unique_id=node.unique_id,
                name=node.name,
                description=node.description,
                materialized=node.config.materialized or "view",
                upstream=tuple(
                    _short_name(u) for u in node.depends_on.nodes if u.startswith("model.")
                ),
                downstream=tuple(
                    _short_name(c)
                    for c in manifest.child_map.get(node.unique_id, [])
                    if c.startswith("model.")
                ),
                columns=columns,
            )
        )
    return DbtProject(
        models=tuple(sorted(models, key=lambda m: m.name)),
        project_name=manifest.metadata.project_name,
    )
