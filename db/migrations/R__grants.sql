-- Re-applied on checksum change; every statement here must be safe to run twice.

revoke all on schema public from public;
revoke create, temporary on database "${flyway:database}" from public;
grant connect on database "${flyway:database}" to dbt_rw, agent_ro, rag_rw, app_rw;

-- dbt_rw: owns analytics and raw (V2); temp tables for dbt unit tests.
grant temporary on database "${flyway:database}" to dbt_rw;
revoke all on schema rag, ops from dbt_rw;

-- agent_ro: read-only on analytics, including tables dbt creates later.
grant usage on schema analytics to agent_ro;
grant select on all tables in schema analytics to agent_ro;
alter default privileges for role dbt_rw in schema analytics grant select on tables to agent_ro;
revoke all on schema raw, rag, ops from agent_ro;
alter role agent_ro set default_transaction_read_only = on;
alter role agent_ro set statement_timeout = '5s';

-- rag_rw: read/write on rag only.
grant usage on schema rag to rag_rw;
grant select, insert, update, delete on all tables in schema rag to rag_rw;
grant usage, select on all sequences in schema rag to rag_rw;
alter default privileges in schema rag grant select, insert, update, delete on tables to rag_rw;
alter default privileges in schema rag grant usage, select on sequences to rag_rw;
revoke all on schema raw, analytics, ops from rag_rw;
-- pgvector is installed in Flyway's default schema; rag_rw needs it to resolve the vector type.
grant usage on schema "${flyway:defaultSchema}" to rag_rw;
alter role rag_rw set search_path = "$user", public, "${flyway:defaultSchema}";

-- app_rw: read/write on ops, read-only on rag.ingest_runs.
grant usage on schema ops to app_rw;
grant select, insert, update, delete on all tables in schema ops to app_rw;
grant usage, select on all sequences in schema ops to app_rw;
alter default privileges in schema ops grant select, insert, update, delete on tables to app_rw;
alter default privileges in schema ops grant usage, select on sequences to app_rw;
revoke all on schema raw, analytics from app_rw;
revoke all on all tables in schema rag from app_rw;
grant usage on schema rag to app_rw;
grant select on rag.ingest_runs to app_rw;

-- Risky built-ins are executable by PUBLIC by default; revoke them from every login role so a
-- query that slips past the app's SQL guard still fails here. Superusers (Flyway) are unaffected.
-- Covers every overload: sleeping, session settings, cancelling/ending other sessions,
-- advisory locks and large objects.
do $$
declare
    fn regprocedure;
begin
    for fn in
        select p.oid::regprocedure
        from pg_proc p
        join pg_namespace n on n.oid = p.pronamespace
        where n.nspname = 'pg_catalog'
          and (
              p.proname in (
                  'pg_sleep', 'pg_sleep_for', 'pg_sleep_until', 'set_config', 'current_setting',
                  'pg_cancel_backend', 'pg_terminate_backend', 'loread', 'lowrite'
              )
              or p.proname like 'pg\_advisory%'
              or p.proname like 'pg\_try\_advisory%'
              or p.proname like 'lo\_%'
          )
    loop
        execute format('revoke execute on function %s from public', fn);
    end loop;
end
$$;
-- Corpus ingest serialises runs with a session advisory lock.
grant execute on function pg_advisory_lock(bigint), pg_advisory_unlock(bigint) to rag_rw;
