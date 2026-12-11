import threading
from collections.abc import Callable
from pathlib import Path

from ledgerline.agent.prompt import load_prompt
from ledgerline.config import Settings
from ledgerline.dbt_metadata.loader import MANIFEST_FILE, ArtifactsNotFoundError, load_project
from ledgerline.dbt_metadata.models import DbtProject
from ledgerline.embeddings.base import Embedder
from ledgerline.embeddings.factory import build_embedder


class AgentResources:
    """Embedder, dbt project and prompt, loaded on first use: the API starts before dbt/ingest."""

    def __init__(
        self,
        settings: Settings,
        embedder_factory: Callable[[Settings], Embedder] = build_embedder,
        project_loader: Callable[[Path], DbtProject] = load_project,
    ) -> None:
        self._settings = settings
        self._embedder_factory = embedder_factory
        self._project_loader = project_loader
        self._embedder: Embedder | None = None
        self._embedder_lock = threading.Lock()
        self._project: DbtProject | None = None
        self._project_mtime: int | None = None
        self._project_lock = threading.Lock()
        self._prompt: str | None = None
        self._prompt_lock = threading.Lock()

    def embedder(self) -> Embedder:
        with self._embedder_lock:
            if self._embedder is None:
                self._embedder = self._embedder_factory(self._settings)
            return self._embedder

    def project(self) -> DbtProject:
        target = self._settings.dbt_target_dir
        manifest = target / MANIFEST_FILE
        with self._project_lock:
            try:
                mtime = manifest.stat().st_mtime_ns
            except FileNotFoundError:
                self._project, self._project_mtime = None, None
                raise ArtifactsNotFoundError((manifest,)) from None
            if self._project is None or mtime != self._project_mtime:
                # mtime read before loading: a write during the load triggers another reload
                self._project = self._project_loader(target)
                self._project_mtime = mtime
            return self._project

    def system_prompt(self) -> str:
        with self._prompt_lock:
            if self._prompt is None:
                self._prompt = load_prompt(
                    self._settings.prompt_version, self._settings.prompts_dir
                )
            return self._prompt
