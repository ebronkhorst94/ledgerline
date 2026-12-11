import re
from collections.abc import Sequence
from math import ceil

from ledgerline.corpus.schema import Chunk
from ledgerline.dbt_metadata.glossary import GlossaryDoc
from ledgerline.dbt_metadata.models import ColumnDoc, DbtProject, ModelDoc

MAX_CHUNK_TOKENS = 400

_H2 = re.compile(r"^## ", re.MULTILINE)


def estimate_tokens(text: str) -> int:
    return ceil(len(text) / 4)


def _join(lines: Sequence[str]) -> str:
    return "\n".join(line for line in lines if line)


def _model_chunk(model: ModelDoc, manifest_hash: str) -> Chunk:
    content = _join(
        [
            f"[model] {model.name} ({model.materialized})",
            model.description,
            f"Materialization: {model.materialized}",
            f"Upstream: {', '.join(model.upstream) or 'none'}",
            f"Downstream: {', '.join(model.downstream) or 'none'}",
            f"Columns: {', '.join(c.name for c in model.columns)}",
        ]
    )
    return Chunk(
        chunk_type="model",
        model_name=model.name,
        column_name=None,
        content=content,
        manifest_hash=manifest_hash,
    )


def _column_chunk(model: ModelDoc, column: ColumnDoc, manifest_hash: str) -> Chunk:
    tests = "; ".join(t.label for t in column.tests)
    content = _join(
        [
            f"[column] {model.name}.{column.name} ({column.data_type or 'unknown'})",
            column.description,
            f"Tests: {tests}" if tests else "",
        ]
    )
    return Chunk(
        chunk_type="column",
        model_name=model.name,
        column_name=column.name,
        content=content,
        manifest_hash=manifest_hash,
    )


def _definition_chunks(doc: GlossaryDoc, manifest_hash: str) -> list[Chunk]:
    def make(label: str, body: str) -> Chunk:
        return Chunk(
            chunk_type="definition",
            model_name=None,
            column_name=None,
            content=_join([f"[definition] {doc.slug} ({label})", body.strip()]),
            manifest_hash=manifest_hash,
        )

    if estimate_tokens(doc.body) <= MAX_CHUNK_TOKENS:
        return [make(doc.title, doc.body)]

    intro, *sections = _H2.split(doc.body)
    chunks = [make(doc.title, intro)] if intro.strip() else []
    for section in sections:
        heading, _, body = section.partition("\n")
        chunks.append(make(f"{doc.title}: {heading.strip()}", body))
    return chunks


def chunk_project(
    project: DbtProject, glossary: Sequence[GlossaryDoc], manifest_hash: str
) -> list[Chunk]:
    chunks = [_model_chunk(m, manifest_hash) for m in project.models]
    chunks += [_column_chunk(m, c, manifest_hash) for m in project.models for c in m.columns]
    for doc in glossary:
        chunks += _definition_chunks(doc, manifest_hash)
    return chunks
