from ledgerline.config import Settings
from ledgerline.embeddings.base import Embedder


class ConfigurationError(ValueError):
    pass


def build_embedder(settings: Settings) -> Embedder:
    match settings.embed_provider:
        case "fastembed":
            from ledgerline.embeddings.fastembed import FastEmbedEmbedder

            return FastEmbedEmbedder(settings.embed_model, settings.embed_cache_dir)
        case "openai":
            from ledgerline.embeddings.openai import OpenAIEmbedder

            if settings.openai_api_key is None or not settings.openai_api_key.get_secret_value():
                raise ConfigurationError("OPENAI_API_KEY is required when EMBED_PROVIDER=openai")
            return OpenAIEmbedder(
                settings.embed_model,
                dimension=settings.embed_dim,
                api_key=settings.openai_api_key,
                batch_size=settings.embed_batch_size,
                timeout_s=settings.embed_timeout_s,
            )
