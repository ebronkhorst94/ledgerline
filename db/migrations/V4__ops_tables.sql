create table ops.agent_runs (
    run_id         uuid primary key default gen_random_uuid(),
    question       text not null,
    prompt_version text not null,
    stop_reason    text not null,
    steps          integer not null default 0,
    input_tokens   integer not null default 0,
    output_tokens  integer not null default 0,
    cost_usd       numeric(12, 6) not null default 0,
    final_sql      text,
    answer         jsonb,
    created_at     timestamptz not null default now()
);

create index agent_runs_created_at_idx on ops.agent_runs (created_at);
