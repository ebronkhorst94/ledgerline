from uuid import UUID

from ledgerline.corpus.ports import IngestRunStore
from ledgerline.corpus.schema import IngestPhase


class RunProgress:
    def __init__(self, store: IngestRunStore, run_id: UUID) -> None:
        self._store = store
        self._run_id = run_id
        self._phase = IngestPhase.LOADING
        self._processed = 0
        self._total = 0

    def phase(self, phase: IngestPhase, total: int = 0) -> None:
        self._phase = phase
        self._processed = 0
        self._total = total
        self._store.update_progress(self._run_id, phase, 0, total)

    def advance(self, n: int) -> None:
        self._processed += n
        self._store.update_progress(self._run_id, self._phase, self._processed, self._total)
