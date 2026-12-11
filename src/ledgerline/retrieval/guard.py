from ledgerline.corpus.schema import IngestRun


class RetrievalError(Exception):
    pass


def check_corpus_model(last_ready: IngestRun | None, embed_model: str) -> None:
    if last_ready is None:
        raise RetrievalError("corpus not built: run `make up`")
    if last_ready.embed_model != embed_model:
        raise RetrievalError(
            f"corpus was embedded with {last_ready.embed_model} but EMBED_MODEL is "
            f"{embed_model}: run `make reindex`"
        )
