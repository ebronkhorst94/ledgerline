import argparse
import logging
import sys

import psycopg

from ledgerline.config import get_settings
from ledgerline.corpus.postgres import PgChunkStore, PgIngestRunStore, ingest_lock
from ledgerline.corpus.schema import IngestState
from ledgerline.db import conninfo
from ledgerline.embeddings.factory import build_embedder
from ledgerline.ingest.pipeline import IngestSources, run_ingest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ledgerline.ingest")
    parser.add_argument("--force", action="store_true", help="re-ingest even if populated")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = get_settings()
    dsn = conninfo(settings, "rag_rw")
    with (
        psycopg.connect(dsn, autocommit=True) as control_conn,
        psycopg.connect(dsn, autocommit=True) as chunk_conn,
    ):
        state = run_ingest(
            sources=IngestSources(settings.dbt_target_dir, settings.definitions_dir),
            embedder_factory=lambda: build_embedder(settings),
            provider=settings.embed_provider,
            model=settings.embed_model,
            chunks=PgChunkStore(chunk_conn),
            runs=PgIngestRunStore(control_conn),
            lock=ingest_lock(control_conn),
            force=args.force,
            batch_size=settings.embed_batch_size,
        )
    return 1 if state is IngestState.FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
