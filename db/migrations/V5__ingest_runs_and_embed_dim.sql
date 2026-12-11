drop index rag.chunks_embedding_hnsw_idx;
alter table rag.chunks alter column embedding type vector(${embed_dim});
create index chunks_embedding_hnsw_idx on rag.chunks using hnsw (embedding vector_cosine_ops);

create table rag.ingest_runs (
    run_id        uuid primary key default gen_random_uuid(),
    state         text not null check (state in ('running', 'succeeded', 'skipped', 'failed')),
    phase         text check (phase in ('loading', 'chunking', 'embedding', 'writing') or phase is null),
    processed     int not null default 0,
    total         int not null default 0,
    chunk_count   int,
    embed_provider text not null,
    embed_model   text not null,
    manifest_hash text,
    error         text,
    started_at    timestamptz not null default now(),
    updated_at    timestamptz not null default now(),
    finished_at   timestamptz
);

create index ingest_runs_started_at_idx on rag.ingest_runs (started_at desc);
