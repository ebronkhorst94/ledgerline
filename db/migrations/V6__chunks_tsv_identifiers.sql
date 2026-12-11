alter table rag.chunks drop column tsv;

alter table rag.chunks add column tsv tsvector generated always as (
    setweight(
        to_tsvector('english', coalesce(model_name, '') || ' ' || coalesce(column_name, '')),
        'A'
    )
    || setweight(to_tsvector('english', content), 'B')
) stored;

create index chunks_tsv_gin_idx on rag.chunks using gin (tsv);
