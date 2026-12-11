from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from ledgerline.api.deps import get_clock, get_run_reader
from ledgerline.corpus.dataset import IndexedDataset, describe_dataset
from ledgerline.corpus.ports import IngestRunReader
from ledgerline.corpus.status import CorpusStatus, derive_status

router = APIRouter(prefix="/corpus")


@router.get("/status", response_model=CorpusStatus)
def corpus_status(
    reader: Annotated[IngestRunReader, Depends(get_run_reader)],
    clock: Annotated[Callable[[], datetime], Depends(get_clock)],
) -> CorpusStatus:
    return derive_status(reader.latest(), reader.last_ready(), clock())


@router.get(
    "/dataset",
    response_model=IndexedDataset,
    responses={404: {"description": "No corpus has been indexed yet"}},
)
def corpus_dataset(reader: Annotated[IngestRunReader, Depends(get_run_reader)]) -> IndexedDataset:
    last_ready = reader.last_ready()
    if last_ready is None:
        raise HTTPException(status_code=404, detail="no dataset indexed yet")
    return describe_dataset(last_ready)
