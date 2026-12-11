from pathlib import Path

from ledgerline.corpus.schema import Chunk
from ledgerline.dbt_metadata.glossary import GlossaryDoc
from ledgerline.dbt_metadata.models import DbtProject
from ledgerline.ingest.chunker import MAX_CHUNK_TOKENS, chunk_project, estimate_tokens


def one(chunks: list[Chunk], kind: str, model: str, column: str | None = None) -> Chunk:
    (found,) = [
        c
        for c in chunks
        if c.chunk_type == kind and c.model_name == model and c.column_name == column
    ]
    return found


def count(chunks: list[Chunk], kind: str) -> int:
    return sum(1 for c in chunks if c.chunk_type == kind)


def test_model_chunk_content(chunks: list[Chunk]) -> None:
    c = one(chunks, "model", "orders")
    assert c.content.splitlines()[0] == "[model] orders (table)"
    assert "Upstream: stg_orders" in c.content and "Downstream: customers" in c.content
    assert "Columns: order_id, status, customer_id" in c.content
    assert c.model_name == "orders" and c.column_name is None


def test_model_without_upstream_says_none(chunks: list[Chunk]) -> None:
    assert "Upstream: none" in one(chunks, "model", "stg_orders").content


def test_column_chunk_header_and_tests(chunks: list[Chunk]) -> None:
    c = one(chunks, "column", "orders", "status")
    assert c.content.splitlines()[0] == "[column] orders.status (text)"
    assert "Tests: accepted_values: [placed, completed]" in c.content


def test_column_without_tests_omits_line(chunks: list[Chunk]) -> None:
    assert "Tests:" not in one(chunks, "column", "orders", "legacy_flag").content


def test_column_without_type_renders_unknown(chunks: list[Chunk]) -> None:
    c = one(chunks, "column", "orders", "discount")
    assert c.content.startswith("[column] orders.discount (unknown)")


def test_counts_match_project(chunks: list[Chunk], project: DbtProject) -> None:
    assert count(chunks, "model") == len(project.models)
    assert count(chunks, "column") == sum(len(m.columns) for m in project.models)


def test_order_is_models_columns_definitions(chunks: list[Chunk]) -> None:
    kinds = [c.chunk_type for c in chunks]
    assert kinds == sorted(kinds, key=["model", "column", "definition"].index)


def test_short_definition_is_one_chunk_even_with_sections(chunks: list[Chunk]) -> None:
    defs = [c for c in chunks if c.content.startswith("[definition] revenue")]
    assert len(defs) == 1
    assert defs[0].content.splitlines()[0] == "[definition] revenue (Revenue)"


def test_long_definition_splits_on_h2(chunks: list[Chunk]) -> None:
    firsts = [c.content.splitlines()[0] for c in chunks]
    headers = [h for h in firsts if "long_term" in h]
    assert headers == [
        "[definition] long_term (Long term)",
        "[definition] long_term (Long term: Section A)",
        "[definition] long_term (Long term: Section B)",
    ]


def test_split_chunks_fit_budget(chunks: list[Chunk]) -> None:
    long = [c for c in chunks if "long_term" in c.content.splitlines()[0]]
    assert all(estimate_tokens(c.content) <= MAX_CHUNK_TOKENS for c in long)


def test_untitled_definition_header_uses_stem(chunks: list[Chunk]) -> None:
    assert any(c.content.splitlines()[0] == "[definition] untitled (untitled)" for c in chunks)


def test_every_chunk_carries_hash(chunks: list[Chunk]) -> None:
    assert {c.manifest_hash for c in chunks} == {"abc123"}


def test_estimate_tokens_rounds_up() -> None:
    assert estimate_tokens("abcde") == 2


def test_long_definition_starting_with_h2_has_no_empty_intro() -> None:
    body = "## A\n" + "alpha " * 200 + "\n## B\n" + "beta " * 200
    doc = GlossaryDoc(slug="x", title="X", body=body, path=Path("x.md"))
    out = chunk_project(DbtProject(models=()), [doc], "h")
    assert [c.content.splitlines()[0] for c in out] == [
        "[definition] x (X: A)",
        "[definition] x (X: B)",
    ]
