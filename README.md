<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/ledgerline-tagline-dark.svg">
    <img alt="ledgerline: an analytics agent for dbt. Ask in English, get SQL you can trust." src="docs/brand/ledgerline-tagline.svg" width="560">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/ebronkhorst94/ledgerline/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/ebronkhorst94/ledgerline/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="LICENSE"><img alt="License: Apache 2.0" src="https://img.shields.io/badge/license-Apache%202.0-0B1F3A"></a>
  <a href="https://github.com/ebronkhorst94/ledgerline/releases/tag/v0.1.0"><img alt="Version 0.1.0" src="https://img.shields.io/badge/version-v0.1.0-14B8A6"></a>
</p>

<p align="center">
  <img alt="Claude Opus 5.5" src="https://img.shields.io/badge/Claude_Opus_5.5-D97757?logo=claude&logoColor=white">
  <img alt="Python" src="https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white">
  <img alt="Next.js" src="https://img.shields.io/badge/Next.js-000000?logo=nextdotjs&logoColor=white">
  <img alt="PostgreSQL + pgvector" src="https://img.shields.io/badge/PostgreSQL_%2B_pgvector-4169E1?logo=postgresql&logoColor=white">
  <img alt="OpenTelemetry" src="https://img.shields.io/badge/OpenTelemetry-000000?logo=opentelemetry&logoColor=white">
  <img alt="Grafana Tempo and Prometheus" src="https://img.shields.io/badge/Grafana_Tempo_%C2%B7_Prometheus-F46800?logo=grafana&logoColor=white">
  <img alt="Docker" src="https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white">
</p>

<p align="center">
  <img alt="How ledgerline answers a question. A Jev safety check screens the question first and refuses prompt-injection attempts. Claude then works in a loop of up to 8 steps: it looks up documentation, checks table schemas and runs read-only SQL behind a SQL guard, stopping early if it hits the token or time budget. A separate Jev judge rates the final answer HIGH, MEDIUM or LOW. The user gets the answer (or just the table), its SQL, assumptions and lineage, and every run is logged and traced." src="docs/diagrams/ledgerline-loop.svg" width="100%">
</p>

> Ask a business question in plain English. The agent finds the right dbt models, writes and runs read-only SQL against Postgres, and answers with the SQL, its assumptions and a confidence rating from an independent judge.

An AI analytics agent built on a real dbt project (jaffle_shop). It shows the parts of AI engineering that matter in production: **retrieval (RAG) over warehouse metadata, a bounded tool-calling agent loop, versioned system prompts, guardrails and end-to-end tracing**. Everything runs locally in Docker.

---

## Requirements

- **Docker** with Compose v2, and **make**
- **Anthropic API key** (`ANTHROPIC_API_KEY`), for the agent (Claude)
- **Jev API key** (`TYPESAFE_API_KEY`) from [console.typesafe.ai/keys](https://console.typesafe.ai/keys). It runs the prompt-injection guard and the answer judge. Without it, every question fails closed with a 503, unless you set `INJECTION_GUARD=off` and `ANSWER_JUDGE=off`.
- Free ports: `3000` (Grafana), `3100` (web UI), `8080` (API), `5432` (Postgres), `4317`/`4318` (OTLP). The app ports can be changed in `.env`.

## Run it

- **Configure:** `cp .env.example .env`, then set `ANTHROPIC_API_KEY` and `TYPESAFE_API_KEY`.
- **Start:** `make up`. This starts Postgres + pgvector, runs migrations, starts Grafana, the API and the web UI, builds the dbt project, and embeds its docs into the search corpus. The first run takes a few minutes.
- **Wait for the corpus** (optional): `make wait-corpus`. Progress is at `http://localhost:8080/corpus/status`.
- **Ask in the browser:** <http://localhost:3100>
- **Ask from the terminal:** `make ask Q="What was gross profit by month?"`
- **Ask over HTTP:** `curl -N localhost:8080/ask -H 'content-type: application/json' -d '{"question":"..."}'` streams the run as server-sent events and ends with a `done` event. Add `"conversation_id"` to ask a follow-up.
- **Stop:** `make down` keeps the data; `make reset` deletes it.

Other commands:

- `make seed` rebuilds dbt and the corpus; `make reindex` rebuilds the corpus only.
- `make search Q="..."` shows the ranked doc chunks for a question.
- `make test`, `make lint`, `make frontend-lint` and `make schema-check` run the checks CI runs.
- `make help` lists every target.

**Configuration:** every limit (steps, tokens, time, SQL timeout and rows, history, judge thresholds) is an env var with a working default; see [`.env.example`](.env.example). To switch embeddings to OpenAI, set `EMBED_PROVIDER=openai`, `EMBED_MODEL=text-embedding-3-small`, `EMBED_DIM=1536` and `OPENAI_API_KEY`, then run `make reset && make up`.

**Troubleshooting:** if `make up` fails on the first run, check `docker compose logs dbt`. If the corpus stays `pending`, check `docker compose logs ingest`.

---

## Observability

Grafana runs at <http://localhost:3000> and needs no login.

**Traces:** every question is one trace in Tempo. Under any answer in the UI, **View Trace** opens it. The trace shows:

- the input guard's decision
- each Claude step: its input, the decision it made, its reasoning when the model returns any, tokens and cost
- every tool call, with its arguments, output, SQL-guard decision, rows and duration
- the answer judge's score
- totals and timing for the whole run

<p align="center">
  <img alt="A ledgerline trace in Grafana Tempo: agent.run with nested spans for guard.input (jev injection_guard), llm step 1 (anthropic.messages.create), tool search_docs and llm step 2, on a timeline of about 9 seconds." src="docs/images/grafana-trace.png" width="100%">
</p>

**Dashboards:**

- **ledgerline** (`/d/ledgerline`): agent runs by stop reason, run latency, steps, LLM tokens and cost, tool calls and errors, and guard decisions.
- **TypeSafe Jev usage** (`/d/ledgerline-jev`): Jev tokens, cost, requests, latency and errors, by service, caller and model.

---

## TODO

- [ ] **Evals:** a question set scored on answer accuracy (result sets compared), refusal correctness, retrieval recall, steps and cost; guard and judge evals; gated in CI and recorded per prompt version
- [ ] **PII redaction** of questions and answers
- [ ] **Lineage view:** a graph of the models a query read, beyond the current list

---

## Contributing

Contributions are welcome. Read [`CONTRIBUTING.md`](CONTRIBUTING.md) for the workflow and [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) for community standards. Report security issues privately as described in [`SECURITY.md`](SECURITY.md).

## License

Licensed under the [Apache License, Version 2.0](LICENSE). See [`NOTICE`](NOTICE).
