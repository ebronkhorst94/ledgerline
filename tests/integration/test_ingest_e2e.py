import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

from ledgerline.dbt_metadata.glossary import load_glossary
from ledgerline.dbt_metadata.loader import load_project

pytestmark = pytest.mark.integration


def run_ingest() -> None:
    subprocess.run([sys.executable, "-m", "ledgerline.ingest"], check=True, timeout=600)


@pytest.fixture(scope="module", autouse=True)
def corpus() -> None:
    run_ingest()


@pytest.fixture
def rag_rw() -> Iterator[psycopg.Connection]:
    conn = psycopg.connect(
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        dbname=os.environ.get("POSTGRES_DB", "ledgerline"),
        user="rag_rw",
        password=os.environ["RAG_RW_PASSWORD"],
        autocommit=True,
    )
    yield conn
    conn.close()


def test_corpus_matches_manifest(rag_rw: psycopg.Connection) -> None:
    project = load_project(Path("dbt/jaffle_shop/target"))
    glossary = load_glossary(Path("docs/definitions"))
    counts = dict(
        rag_rw.execute("select chunk_type, count(*) from rag.chunks group by 1").fetchall()
    )
    assert counts["model"] == len(project.models)
    assert counts["column"] == sum(len(m.columns) for m in project.models)
    assert counts["definition"] >= len(glossary)


def test_identifiers_needed_by_retrieval_checks_are_present(rag_rw: psycopg.Connection) -> None:
    needles = ("customers.lifetime_spend_pretax", "products.product_type", "[definition] revenue")
    for needle in needles:
        assert rag_rw.execute(
            "select 1 from rag.chunks where content like %s", (f"%{needle}%",)
        ).fetchone()


def test_keyword_search_ranks_exact_identifier_first(rag_rw: psycopg.Connection) -> None:
    row = rag_rw.execute(
        """
        select content from rag.chunks, websearch_to_tsquery('english', 'lifetime_spend_pretax') q
        where tsv @@ q
        order by ts_rank(tsv, q) desc, id
        limit 1
        """
    ).fetchone()
    assert row is not None
    assert row[0].startswith("[column] customers.lifetime_spend_pretax")


def test_second_run_is_skipped(rag_rw: psycopg.Connection) -> None:
    before = rag_rw.execute("select max(id) from rag.chunks").fetchone()
    run_ingest()
    assert rag_rw.execute("select max(id) from rag.chunks").fetchone() == before
    latest = rag_rw.execute(
        "select state from rag.ingest_runs order by started_at desc limit 1"
    ).fetchone()
    assert latest == ("skipped",)
