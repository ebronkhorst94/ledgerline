import re

from pydantic import BaseModel, ConfigDict

from ledgerline.corpus.schema import ChunkType

_DEFINITION_HEADER = re.compile(r"\[definition\] (\S+)")


class SearchResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    chunk_id: int
    chunk_type: ChunkType
    model_name: str | None
    column_name: str | None
    content: str
    vector_rank: int | None
    keyword_rank: int | None
    score: float

    @property
    def key(self) -> str:
        if self.chunk_type == "column":
            return f"{self.model_name}.{self.column_name}"
        if self.chunk_type == "model":
            return self.model_name or f"model:{self.chunk_id}"
        header = _DEFINITION_HEADER.match(self.content)
        return f"definition:{header.group(1) if header else self.chunk_id}"
