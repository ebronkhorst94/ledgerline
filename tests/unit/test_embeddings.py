from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from ledgerline.config import Settings
from ledgerline.embeddings.base import EmbeddingError
from ledgerline.embeddings.factory import ConfigurationError, build_embedder
from ledgerline.embeddings.openai import OpenAIEmbedder
from tests.fakes import FakeEmbedder


@pytest.fixture(autouse=True)
def _no_embed_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("EMBED_PROVIDER", "EMBED_MODEL", "EMBED_DIM", "EMBED_CACHE_DIR", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)


class _FakeClient:
    def __init__(self, width: int | None = None) -> None:
        self.batches: list[list[str]] = []
        self.width = width
        self.embeddings = self

    def create(self, *, model: str, input: list[str], dimensions: int) -> Any:
        self.batches.append(list(input))
        width = self.width or dimensions
        data = [
            SimpleNamespace(index=i, embedding=[float(self._n(text))] * width)
            for i, text in enumerate(input)
        ]
        return SimpleNamespace(data=list(reversed(data)))

    @staticmethod
    def _n(text: str) -> int:
        return ord(text) - ord("a")


def test_factory_builds_fastembed_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[tuple[str, Path | None]] = []
    monkeypatch.setattr(
        "ledgerline.embeddings.fastembed.FastEmbedEmbedder.__init__",
        lambda self, model_name, cache_dir=None: created.append((model_name, cache_dir)),
    )
    build_embedder(Settings(_env_file=None))
    assert created == [("BAAI/bge-small-en-v1.5", None)]


def test_factory_openai_requires_api_key() -> None:
    with pytest.raises(ConfigurationError, match="OPENAI_API_KEY"):
        build_embedder(
            Settings(
                _env_file=None,
                embed_provider="openai",
                embed_model="text-embedding-3-small",
                embed_dim=1536,
            )
        )


def test_factory_openai_treats_empty_api_key_as_missing() -> None:
    with pytest.raises(ConfigurationError, match="OPENAI_API_KEY"):
        build_embedder(
            Settings(
                _env_file=None,
                embed_provider="openai",
                embed_model="text-embedding-3-small",
                embed_dim=1536,
                openai_api_key="",
            )
        )


def test_openai_embedder_batches_and_preserves_order() -> None:
    client = _FakeClient()
    embedder = OpenAIEmbedder("text-embedding-3-small", dimension=3, client=client, batch_size=2)
    vectors = embedder.embed_documents(["a", "b", "c"])
    assert vectors == [[0.0, 0.0, 0.0], [1.0, 1.0, 1.0], [2.0, 2.0, 2.0]]
    assert client.batches == [["a", "b"], ["c"]]


def test_openai_embedder_rejects_wrong_dimension() -> None:
    embedder = OpenAIEmbedder("m", dimension=3, client=_FakeClient(width=2))
    with pytest.raises(EmbeddingError, match="expected 3"):
        embedder.embed_query("a")


def test_fake_embedder_is_deterministic() -> None:
    assert FakeEmbedder().embed_query("a") == FakeEmbedder().embed_query("a")
