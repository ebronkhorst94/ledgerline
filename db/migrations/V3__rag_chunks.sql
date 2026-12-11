create table rag.chunks (
    id            bigserial primary key,
    chunk_type    text not null check (chunk_type in ('model', 'column', 'definition')),
    model_name    text,
    column_name   text,
    content       text not null,
    embedding     vector(${embed_dim}) not null,
    tsv           tsvector generated always as (to_tsvector('english', content)) stored,
    manifest_hash text not null,
    created_at    timestamptz not null default now()
);

create index chunks_embedding_hnsw_idx on rag.chunks using hnsw (embedding vector_cosine_ops);
create index chunks_tsv_gin_idx on rag.chunks using gin (tsv);
create index chunks_manifest_hash_idx on rag.chunks (manifest_hash);
