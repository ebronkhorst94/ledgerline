from collections.abc import Sequence
from typing import Any, Protocol

from pydantic import SecretStr

from ledgerline.embeddings.base import EmbeddingError, Vector


class _EmbeddingsAPI(Protocol):
    def create(self, *, model: str, input: list[str], dimensions: int) -> Any: ...


class OpenAIClientLike(Protocol):
    @property
    def embeddings(self) -> _EmbeddingsAPI: ...


class OpenAIEmbedder:
    provider = "openai"

    def __init__(
        self,
        model_name: str,
        *,
        dimension: int,
        client: OpenAIClientLike | None = None,
        api_key: SecretStr | None = None,
        batch_size: int = 128,
        timeout_s: float = 30.0,
    ) -> None:
        if client is None:
            from openai import OpenAI

            client = OpenAI(
                api_key=api_key.get_secret_value() if api_key else None,
                max_retries=5,
                timeout=timeout_s,
            )
        self._client = client
        self._model_name = model_name
        self._dimension = dimension
        self._batch_size = batch_size

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed_documents(self, texts: Sequence[str]) -> list[Vector]:
        vectors: list[Vector] = []
        for start in range(0, len(texts), self._batch_size):
            vectors.extend(self._embed_batch(list(texts[start : start + self._batch_size])))
        return vectors

    def embed_query(self, text: str) -> Vector:
        return self._embed_batch([text])[0]

    def _embed_batch(self, batch: list[str]) -> list[Vector]:
        response = self._client.embeddings.create(
            model=self._model_name, input=batch, dimensions=self._dimension
        )
        items = sorted(response.data, key=lambda item: item.index)
        if len(items) != len(batch):
            raise EmbeddingError(f"expected {len(batch)} embeddings, got {len(items)}")
        vectors: list[Vector] = []
        for item in items:
            vector = list(item.embedding)
            if len(vector) != self._dimension:
                raise EmbeddingError(f"expected {self._dimension} dimensions, got {len(vector)}")
            vectors.append(vector)
        return vectors
