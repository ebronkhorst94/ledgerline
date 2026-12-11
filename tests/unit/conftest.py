from pathlib import Path

import pytest

from ledgerline.corpus.schema import Chunk
from ledgerline.dbt_metadata.glossary import load_glossary
from ledgerline.dbt_metadata.loader import load_project
from ledgerline.dbt_metadata.models import DbtProject
from ledgerline.ingest.chunker import chunk_project

FIXTURE_DIR = Path(__file__).parent.parent / "fixtures" / "dbt"


@pytest.fixture
def project() -> DbtProject:
    return load_project(FIXTURE_DIR)


DEFINITIONS_DIR = Path(__file__).parent.parent / "fixtures" / "definitions"


@pytest.fixture
def chunks(project: DbtProject) -> list[Chunk]:
    return chunk_project(project, load_glossary(DEFINITIONS_DIR), "abc123")
