import os
import shutil
import threading
import time
from pathlib import Path

import pytest

from ledgerline.api.agent_resources import AgentResources
from ledgerline.config import Settings
from ledgerline.dbt_metadata.loader import ArtifactsNotFoundError, load_project
from ledgerline.dbt_metadata.models import DbtProject
from ledgerline.embeddings.base import Embedder
from tests.fakes import FakeEmbedder

FIXTURE_DIR = Path(__file__).parent.parent / "fixtures" / "dbt"


def settings(target: Path, prompts: Path | None = None) -> Settings:
    return Settings(dbt_target_dir=target, prompts_dir=prompts or Path("prompts"))


def test_embedder_built_once_under_concurrent_first_use() -> None:
    calls: list[int] = []

    def factory(_: Settings) -> Embedder:
        calls.append(1)
        time.sleep(0.05)
        return FakeEmbedder()

    resources = AgentResources(settings(FIXTURE_DIR), embedder_factory=factory)
    barrier = threading.Barrier(2)
    got: list[Embedder] = []

    def use() -> None:
        barrier.wait()
        got.append(resources.embedder())

    threads = [threading.Thread(target=use) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(calls) == 1
    assert got[0] is got[1]


def test_project_reloads_when_manifest_mtime_changes(tmp_path: Path) -> None:
    target = tmp_path / "target"
    shutil.copytree(FIXTURE_DIR, target)
    loads: list[Path] = []

    def loader(path: Path) -> DbtProject:
        loads.append(path)
        return load_project(path)

    resources = AgentResources(settings(target), project_loader=loader)
    first = resources.project()
    assert resources.project() is first
    assert len(loads) == 1

    manifest = target / "manifest.json"
    stat = manifest.stat()
    os.utime(manifest, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))

    assert resources.project() is not first
    assert len(loads) == 2


def test_project_missing_dir_raises(tmp_path: Path) -> None:
    resources = AgentResources(settings(tmp_path / "nope"))
    with pytest.raises(ArtifactsNotFoundError):
        resources.project()


def test_project_recovers_once_artifacts_appear(tmp_path: Path) -> None:
    target = tmp_path / "target"
    resources = AgentResources(settings(target))
    with pytest.raises(ArtifactsNotFoundError):
        resources.project()
    shutil.copytree(FIXTURE_DIR, target)
    assert resources.project().models


def test_system_prompt_read_once(tmp_path: Path) -> None:
    prompt = tmp_path / "system.v3.md"
    prompt.write_text("v1 text")
    resources = AgentResources(settings(FIXTURE_DIR, tmp_path))
    assert resources.system_prompt() == "v1 text"
    prompt.write_text("changed")
    assert resources.system_prompt() == "v1 text"
