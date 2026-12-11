from collections.abc import Sequence
from typing import Protocol

type Vector = list[float]


class EmbeddingError(Exception):
    pass


class Embedder(Protocol):
    @property
    def provider(self) -> str: ...

    @property
    def model_name(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    def embed_documents(self, texts: Sequence[str]) -> list[Vector]: ...

    def embed_query(self, text: str) -> Vector: ...
