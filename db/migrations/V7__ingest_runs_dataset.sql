alter table rag.ingest_runs
    add column project_name        text,
    add column model_count         int,
    add column glossary_term_count int;
