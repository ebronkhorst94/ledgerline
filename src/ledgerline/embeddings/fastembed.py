from collections.abc import Sequence
from pathlib import Path
from typing import Any

from fastembed import TextEmbedding

from ledgerline.embeddings.base import EmbeddingError, Vector


class FastEmbedEmbedder:
    provider = "fastembed"

    def __init__(self, model_name: str, cache_dir: Path | None = None) -> None:
        supported: list[dict[str, Any]] = TextEmbedding.list_supported_models()
        entry = next((m for m in supported if m["model"] == model_name), None)
        if entry is None:
            raise EmbeddingError(f"fastembed does not support model {model_name!r}")
        self._model_name = model_name
        self._dimension = int(entry["dim"])
        self._model = TextEmbedding(
            model_name=model_name, cache_dir=str(cache_dir) if cache_dir else None
        )

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed_documents(self, texts: Sequence[str]) -> list[Vector]:
        return [v.tolist() for v in self._model.passage_embed(list(texts))]

    def embed_query(self, text: str) -> Vector:
        return list(next(iter(self._model.query_embed(text))).tolist())
