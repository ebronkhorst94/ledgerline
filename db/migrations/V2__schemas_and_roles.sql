create role dbt_rw login password '${dbt_rw_password}';
create role agent_ro login password '${agent_ro_password}';
create role rag_rw login password '${rag_rw_password}';
create role app_rw login password '${app_rw_password}';

create schema analytics authorization dbt_rw;
create schema raw authorization dbt_rw;
create schema rag;
create schema ops;
