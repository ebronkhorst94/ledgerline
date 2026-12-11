from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, NonNegativeInt, PositiveFloat, PositiveInt, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "ledgerline"
    db_pool_timeout_s: PositiveFloat = 2.0
    otel_exporter_otlp_endpoint: str = "http://localhost:4318"
    otel_metrics_enabled: bool = False
    otel_metric_export_interval_ms: PositiveInt = 15000
    otel_traces_enabled: bool = False

    embed_provider: Literal["fastembed", "openai"] = "fastembed"
    embed_model: str = "BAAI/bge-small-en-v1.5"
    embed_dim: int = 384
    embed_cache_dir: Path | None = None
    embed_batch_size: int = 32
    openai_api_key: SecretStr | None = None
    embed_timeout_s: PositiveFloat = 30.0

    rag_rw_password: SecretStr | None = None
    app_rw_password: SecretStr | None = None
    agent_ro_password: SecretStr | None = None

    llm_model: str = "claude-opus-5-5"
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    llm_max_tokens: int = 16000
    llm_max_retries: int = 2
    llm_refusal_fallback: bool = True
    llm_thinking_display: Literal["summarized", "omitted"] = "summarized"
    llm_min_call_seconds: PositiveInt = 10
    llm_backoff_base_s: PositiveFloat = 0.5
    llm_backoff_max_s: PositiveFloat = 8.0
    llm_retry_after_max_s: PositiveFloat = 60.0
    agent_max_steps: PositiveInt = 8
    agent_max_tokens: PositiveInt = 40000
    agent_max_seconds: PositiveInt = 120
    history_max_turns: NonNegativeInt = 8
    history_max_rows: NonNegativeInt = 50

    sql_statement_timeout_ms: PositiveInt = 5000
    sql_max_rows: PositiveInt = 100
    search_docs_default_k: PositiveInt = 6
    search_docs_max_k: PositiveInt = 10
    retrieval_candidates: PositiveInt = 20
    prompt_version: str = "system.v3"
    prompts_dir: Path = Path("prompts")

    typesafe_api_key: SecretStr | None = None
    typesafe_base_url: str = "https://api.typesafe.ai"
    typesafe_default_model: str = "jev-latest"
    jev_timeout_ms: PositiveInt = 1000
    jev_max_retries: NonNegativeInt = 1

    injection_guard: Literal["jev", "off"] = "jev"
    injection_guard_prompt: str = "injection_guard.v1"
    injection_guard_threshold: Annotated[float, Field(ge=0, le=1)] = 0.5

    answer_judge: Literal["jev", "off"] = "jev"
    answer_judge_prompt: str = "answer_judge.v2"
    judge_high_threshold: Annotated[float, Field(ge=0, le=1)] = 0.8
    judge_medium_threshold: Annotated[float, Field(ge=0, le=1)] = 0.5
    judge_max_rows: PositiveInt = 30
    judge_max_earlier: NonNegativeInt = 3
    judge_max_supporting: NonNegativeInt = 6
    judge_max_supporting_rows: PositiveInt = 10

    dbt_target_dir: Path = Path("dbt/jaffle_shop/target")
    definitions_dir: Path = Path("docs/definitions")

    @model_validator(mode="after")
    def _ordered_limits(self) -> "Settings":
        if self.judge_medium_threshold > self.judge_high_threshold:
            raise ValueError("JUDGE_MEDIUM_THRESHOLD must not exceed JUDGE_HIGH_THRESHOLD")
        if self.search_docs_default_k > self.search_docs_max_k:
            raise ValueError("SEARCH_DOCS_DEFAULT_K must not exceed SEARCH_DOCS_MAX_K")
        if self.llm_backoff_base_s > self.llm_backoff_max_s:
            raise ValueError("LLM_BACKOFF_BASE_S must not exceed LLM_BACKOFF_MAX_S")
        return self


def get_settings() -> Settings:
    return Settings()
