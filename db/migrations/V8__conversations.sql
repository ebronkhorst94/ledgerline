create table ops.conversations (
    conversation_id uuid primary key,
    title           text not null,
    created_at      timestamptz not null default now(),
    updated_at      timestamptz not null default now()
);

create index conversations_updated_at_idx on ops.conversations (updated_at desc);

-- run_id is not a foreign key: the run log is best effort (BestEffortRunLog).
create table ops.conversation_turns (
    conversation_id uuid not null references ops.conversations on delete cascade,
    position        integer not null,
    run_id          uuid not null,
    question        text not null,
    response        jsonb not null,
    tools           jsonb not null default '[]'::jsonb,
    created_at      timestamptz not null default now(),
    primary key (conversation_id, position)
);
